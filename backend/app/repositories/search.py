"""Parameterized SQL search, correlated filters and bounded facet aggregation."""

from sqlalchemy import String, case, cast, func, literal, or_, select, true, union_all
from sqlalchemy.orm import Session, aliased

from app.models import Asset, Category, Dependency, Package, Project
from app.schemas.search import AssetFacetQuery, AssetFilters, AssetSearchQuery


def _pattern(value: str) -> str:
    return value.replace("/", "//").replace("%", "/%").replace("_", "/_")


def _duplicates(asset_id, sha256):
    other = aliased(Asset, name="duplicate_candidate")
    return select(other.id).where(sha256.is_not(None), other.sha256 == sha256, other.id != asset_id).correlate(asset_id.table).exists()


def _metadata_status():
    raw = Asset.asset_metadata["unity_metadata"]["status"].as_string()
    return case((raw.in_(("valid", "missing", "malformed", "unsupported")), raw), else_="not_extracted")


def _relevance(q: str | None):
    if not q:
        return literal(0)
    phrase = _pattern(q)
    return case(
        (Asset.name.ilike(phrase, escape="/"), 60),
        (Asset.name.ilike(phrase + "%", escape="/"), 50),
        (Asset.name.ilike("%" + phrase + "%", escape="/"), 40),
        (Asset.original_path.ilike(phrase, escape="/"), 30),
        (Asset.original_path.ilike(phrase + "%", escape="/"), 20),
        (Asset.original_path.ilike("%" + phrase + "%", escape="/"), 10), else_=0,
    )


def _criteria(query: AssetFilters) -> list:
    conditions = []
    if query.q:
        contains = "%" + _pattern(query.q) + "%"
        conditions.append(or_(Asset.name.ilike(contains, escape="/"), Asset.original_path.ilike(contains, escape="/")))
    for column, value in ((Asset.category_id, query.category_id), (Category.slug, query.category_slug),
                          (Asset.extension, query.extension), (Asset.package_id, query.package_id),
                          (Package.project_id, query.project_id), (Asset.unity_guid, query.unity_guid),
                          (Asset.sha256, query.sha256)):
        if value is not None:
            conditions.append(column == value)
    for column, lower, upper in ((Asset.file_size, query.min_file_size, query.max_file_size),
                                 (Asset.created_at, query.created_from, query.created_to),
                                 (Package.created_at, query.imported_from, query.imported_to)):
        if lower is not None:
            conditions.append(column >= lower)
        if upper is not None:
            conditions.append(column <= upper)
    if query.metadata_status is not None:
        conditions.append(_metadata_status() == query.metadata_status)
    if query.has_duplicates is not None:
        duplicate = _duplicates(Asset.id, Asset.sha256)
        conditions.append(duplicate if query.has_duplicates else ~duplicate)
    if query.dependency_status is not None:
        dependency = select(Dependency.id).where(Dependency.source_asset_id == Asset.id).correlate(Asset)
        if query.dependency_status == "none":
            conditions.append(~dependency.exists())
        else:
            conditions.append(dependency.where(Dependency.resolution_status == query.dependency_status).exists())
    return conditions


def _base(query: AssetFilters, *columns):
    # Category and package relationships are many-to-one. EXISTS handles
    # one-to-many dependencies/duplicates without multiplying result rows.
    return select(*columns).select_from(Asset).join(Category, Category.id == Asset.category_id).join(
        Package, Package.id == Asset.package_id
    ).where(*_criteria(query))


def _ordering(columns, field: str, direction: str):
    primary = func.lower(columns.name) if field == "name" else columns[field]
    primary = primary.desc() if direction == "desc" else primary.asc()
    return primary, func.lower(columns.name).asc(), columns.name.asc(), columns.original_path.asc(), columns.id.asc()


def search_page(session: Session, query: AssetSearchQuery):
    matched = _base(
        query, Asset.id, Asset.name, Asset.category_id, Asset.extension, Asset.original_path,
        Asset.file_size, Asset.package_id, Asset.unity_guid, Asset.sha256, Asset.created_at, Asset.updated_at,
        _metadata_status().label("metadata_status"), _relevance(query.q).label("relevance"),
    ).cte("matched_assets")
    field, direction = query.ordering()
    page = select(matched).order_by(*_ordering(matched.c, field, direction)).offset(query.offset).limit(query.limit).cte("asset_page")
    summary = select(func.count().label("total")).select_from(matched).cte("asset_summary")
    statement = (
        select(summary.c.total, page, Category.name.label("category_name"), Category.slug.label("category_slug"),
               Package.name.label("package_name"), Package.source_type, Package.created_at.label("imported_at"),
               Project.id.label("project_id"), Project.name.label("project_name"), Project.project_type,
               _duplicates(page.c.id, page.c.sha256).label("has_duplicates"))
        .select_from(summary).outerjoin(page, true()).outerjoin(Category, Category.id == page.c.category_id)
        .outerjoin(Package, Package.id == page.c.package_id).outerjoin(Project, Project.id == Package.project_id)
        .order_by(*_ordering(page.c, field, direction))
    )
    # The count anchor returns total even beyond the final page. Items, counts
    # and provenance share one PostgreSQL statement snapshot.
    return session.execute(statement).mappings().all()


def facet_page(session: Session, query: AssetFacetQuery):
    matched = _base(query, Asset.category_id, Asset.extension, Asset.package_id, Package.project_id).cte("facet_assets")
    empty_slug = cast(literal(None), String)
    categories = (
        select(literal("categories").label("dimension"), cast(Category.id, String).label("value"),
               Category.name.label("name"), Category.slug.label("slug"), func.count().label("asset_count"))
        .select_from(matched).join(Category, Category.id == matched.c.category_id)
        .group_by(Category.id, Category.name, Category.slug)
    )
    extensions = select(literal("extensions"), matched.c.extension, matched.c.extension, empty_slug, func.count()).group_by(matched.c.extension)
    packages = (
        select(literal("packages"), cast(Package.id, String), Package.name, empty_slug, func.count())
        .select_from(matched).join(Package, Package.id == matched.c.package_id).group_by(Package.id, Package.name)
    )
    projects = (
        select(literal("projects"), cast(Project.id, String), Project.name, empty_slug, func.count())
        .select_from(matched).join(Project, Project.id == matched.c.project_id).group_by(Project.id, Project.name)
    )
    groups = union_all(categories, extensions, packages, projects).cte("facet_groups")
    ranked = select(groups, func.row_number().over(
        partition_by=groups.c.dimension,
        order_by=(groups.c.asset_count.desc(), func.lower(groups.c.name), groups.c.name, groups.c.value),
    ).label("position")).cte("ranked_facets")
    values = select(ranked).where(ranked.c.position > query.facet_offset,
                                  ranked.c.position <= query.facet_offset + query.facet_limit).cte("facet_values")
    dimensions = select(groups.c.dimension, func.count().label("total_values")).group_by(groups.c.dimension).cte("facet_dimensions")
    summary = select(func.count().label("total_assets"), func.count(case(
        (matched.c.project_id.is_(None), 1)
    )).label("unassigned_project_assets")).select_from(matched).cte("facet_summary")
    statement = (
        select(summary, dimensions.c.dimension, dimensions.c.total_values,
               values.c.value, values.c.name, values.c.slug, values.c.asset_count)
        .select_from(summary).outerjoin(dimensions, true()).outerjoin(values, values.c.dimension == dimensions.c.dimension)
        .order_by(dimensions.c.dimension, values.c.position)
    )
    return session.execute(statement).mappings().all()
