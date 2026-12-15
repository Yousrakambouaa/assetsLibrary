import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useLocation, useNavigate, useParams } from 'react-router';
import { ArrowLeft, PackageOpen } from 'lucide-react';
import { Button } from '@/components/ui';
import { ButtonLink } from '@/components/navigation/ButtonLink';
import { QueryView } from '@/components/ui/QueryView';
import { useAsset } from '@/hooks/useLibraryQueries';
import { AssetPreview } from '@/features/asset-preview/AssetPreview';
import {
  InspectionDisclosure,
  InspectionPager,
  StatusBadge,
} from '@/features/asset-inspection/InspectionControls';
import { useCollectionSelection } from '@/features/asset-library/useCollectionPreferences';
import {
  kindLabel,
  logicalApi,
  type Logical,
  type Physical,
} from '@/features/logical-assets/logical-api';
import { LogicalPreview } from '@/features/logical-assets/LogicalPreview';
import { ExportDialog } from '@/features/export/ExportDialog';
import '@/features/logical-assets/curated.css';
import '@/features/asset-preview/preview.css';
import '../inspection/inspection.css';

const resourceGroups: Record<string, string> = {
  '.fbx': 'Models',
  '.obj': 'Models',
  '.gltf': 'Models',
  '.glb': 'Models',
  '.png': 'Textures',
  '.jpg': 'Textures',
  '.jpeg': 'Textures',
  '.tga': 'Textures',
  '.psd': 'Textures',
  '.exr': 'Textures',
  '.dds': 'Textures',
  '.webp': 'Textures',
  '.tiff': 'Textures',
  '.mat': 'Materials',
  '.physicsmaterial2d': 'Materials',
  '.physicmaterial': 'Materials',
  '.anim': 'Animations',
  '.controller': 'Animations',
  '.overridecontroller': 'Animations',
  '.cs': 'Scripts',
  '.wav': 'Audio',
  '.mp3': 'Audio',
  '.ogg': 'Audio',
  '.flac': 'Audio',
  '.prefab': 'Prefabs',
  '.asset': 'Unity data',
  '.unity': 'Scenes',
  '.shader': 'Shaders',
  '.cginc': 'Shaders',
  '.ttf': 'Fonts',
  '.otf': 'Fonts',
};

function PhysicalLink({ file }: { file: Pick<Physical, 'id' | 'name'> }) {
  return (
    <Link to={'/assets/' + encodeURIComponent(file.id)} state={{ fromInspection: true }}>
      {file.name}
    </Link>
  );
}

function ResourceList({ item }: { item: Logical }) {
  const [page, setPage] = useState(0);
  const files = useQuery({
    queryKey: ['logical-assets', item.id, 'files', page],
    queryFn: ({ signal }) => logicalApi.files(item.id, page * 48, signal),
  });
  return (
    <section className="inspection-panel" aria-label="Associated resources">
      <h2>Associated resources</h2>
      <div className="inspection-panel__body">
        <QueryView query={files} label="Loading associated resources…">
          {(data) => {
            const groups = new Map<string, Physical[]>();
            for (const file of data.items) {
              if (file.id === item.entry.id) continue;
              const extension = file.extension.toLowerCase();
              const group = Object.hasOwn(resourceGroups, extension)
                ? resourceGroups[extension]
                : 'Other resources';
              groups.set(group, [...(groups.get(group) ?? []), file]);
            }
            const coverage = data.coverage;
            const unresolved = Object.entries(coverage.resolution_statuses).filter(
              ([key]) => key !== 'resolved' && key !== 'builtin',
            );
            const incomplete = Object.entries(coverage.scan_statuses)
              .filter(([key]) => key !== 'scanned')
              .reduce((sum, [, count]) => sum + count, 0);
            return (
              <>
                <p>
                  <strong>
                    {Math.max(0, data.total - 1).toLocaleString()} associated files returned
                  </strong>
                </p>
                {coverage.truncated && (
                  <p className="inspection-notice">
                    Traversal reached its {coverage.limits_reached.join(', ')} limit. More resources
                    may exist.
                  </p>
                )}
                {unresolved.length > 0 && (
                  <p className="inspection-notice">
                    Unresolved references ·{' '}
                    {unresolved
                      .map(([key, count]) => count + ' ' + key.replaceAll('_', ' '))
                      .join(', ')}
                  </p>
                )}
                {incomplete > 0 && (
                  <p>
                    {incomplete} {incomplete === 1 ? 'file has' : 'files have'} incomplete
                    dependency scan coverage.
                  </p>
                )}
                {!groups.size && <p>No associated files were detected on this page.</p>}
                <div className="logical-resources">
                  {[...groups]
                    .sort(([a], [b]) => a.localeCompare(b))
                    .map(([group, entries]) => (
                      <section key={group}>
                        <h3>{group}</h3>
                        <ul>
                          {entries.map((file) => (
                            <li key={file.id}>
                              <PhysicalLink file={file} />
                              <span>{file.depth === 1 ? 'Direct' : 'Indirect'}</span>
                            </li>
                          ))}
                        </ul>
                      </section>
                    ))}
                </div>
                <InspectionPager
                  label="Associated files"
                  page={page}
                  lastPage={Math.max(0, Math.ceil(data.total / data.limit) - 1)}
                  onChange={setPage}
                />
                <p className="inspection-note">{coverage.coverage_note}</p>
              </>
            );
          }}
        </QueryView>
      </div>
    </section>
  );
}

function ReferenceView({ id }: { id: string }) {
  const [page, setPage] = useState(0);
  const query = useQuery({
    queryKey: ['logical-assets', id, 'references', page],
    queryFn: ({ signal }) => logicalApi.references(id, page * 48, signal),
  });
  return (
    <QueryView query={query}>
      {(data) => (
        <>
          <p>
            {data.total} references returned. {data.coverage.truncated && 'Traversal truncated.'}
          </p>
          <ul className="inspection-reference-list">
            {data.items.map((edge, index) => (
              <li key={edge.reference_id ?? edge.source_id + edge.guid + index}>
                <StatusBadge value={edge.status} /> <code>{edge.guid}</code> ·{' '}
                {edge.type.replaceAll('_', ' ')} · {edge.origin}
              </li>
            ))}
          </ul>
          <InspectionPager
            label="Logical references"
            page={page}
            lastPage={Math.max(0, Math.ceil(data.total / data.limit) - 1)}
            onChange={setPage}
          />
        </>
      )}
    </QueryView>
  );
}

function Evidence({ id }: { id: string }) {
  const query = useQuery({
    queryKey: ['logical-assets', id, 'evidence'],
    queryFn: ({ signal }) => logicalApi.evidence(id, signal),
  });
  return (
    <QueryView query={query}>
      {(data) => (
        <pre className="inspection-json" aria-label="Discovery evidence" tabIndex={0}>
          {JSON.stringify(data.evidence, null, 2)}
        </pre>
      )}
    </QueryView>
  );
}

function EntryPreview({ id }: { id: string }) {
  const query = useAsset(id);
  return (
    <QueryView query={query} label="Loading entry file?">
      {(asset) => (
        <AssetPreview asset={asset} fallback={<p>Visual preview unavailable for this entry.</p>} />
      )}
    </QueryView>
  );
}

function LogicalEntry({ item }: { item: Logical }) {
  const selection = useCollectionSelection();
  const [exporting, setExporting] = useState(false);
  const isSelected = selection.selected.has(item.id);
  const physicalLink = '/assets/' + encodeURIComponent(item.entry.id);
  return (
    <div className="inspection-content">
      <article className="inspection-panel logical-identity" aria-label="Reusable asset">
        <div className="inspection-panel__body">
          <span className="arca-category-label" data-tone="lavender">
            {kindLabel(item.kind)}
          </span>
          <h2>{item.name}</h2>
          <p>{item.classification ?? 'Discovery description unavailable.'}</p>
          <p>
            <Link to={'/vault/' + encodeURIComponent(item.source.package_id)}>
              {item.source.package_name}
            </Link>
          </p>
          <label className="inspection-select">
            <input type="checkbox" checked={isSelected} onChange={() => selection.change([item])} />
            Select for collection
          </label>
          <Button onClick={() => setExporting(true)}>
            <PackageOpen size={17} aria-hidden="true" /> Export this asset
          </Button>
        </div>
        <ExportDialog
          open={exporting}
          onClose={() => setExporting(false)}
          selected={[[item.id, item.name]]}
          selectionType="logical"
        />
        {item.kind === 'model' && <LogicalPreview item={item} detail />}
        {item.id === '73a3a5e6-9350-5b11-861e-02a3657fd4fe' && (
          <p className="logical-preview-note">
            <PhysicalLink
              file={{
                id: '886ba4a0-a329-44e8-8775-94df432bd70e',
                name: 'Inspect Colonel body mesh',
              }}
            />
            {' ? Geometry only. Prefab materials, pose and equipment are outside this preview.'}
          </p>
        )}
        {item.kind === 'vfx' || item.preview?.kind === 'text' || item.preview?.kind === 'unity' ? (
          <LogicalPreview item={item} detail />
        ) : (
          <EntryPreview id={item.entry.id} />
        )}
      </article>
      {!!item.documentation?.length && (
        <section className="inspection-panel" aria-label="Documentation and licenses">
          <h2>Documentation and licenses</h2>
          <div className="inspection-panel__body">
            <p>
              Discovery found these documents in ancestor folders. Their terms need to be checked
              for this asset.
            </p>
            <ul className="inspection-reference-list">
              {item.documentation.map((doc) => (
                <li key={doc.id}>
                  <PhysicalLink file={{ id: doc.id, name: doc.path }} /> · {kindLabel(doc.kind)}
                </li>
              ))}
            </ul>
          </div>
        </section>
      )}
      <InspectionDisclosure title="Advanced Details">
        <ResourceList item={item} />
        <div className="inspection-content inspection-panel__body">
          <p>
            Classification confidence · <StatusBadge value={item.confidence} />
          </p>
          <ButtonLink to={physicalLink} state={{ fromInspection: true }} variant="secondary">
            Inspect entry file, identifiers and dependency graph
          </ButtonLink>
          {(item.preview?.kind === 'text' || item.preview?.kind === 'unity') && (
            <InspectionDisclosure title="Entry source and serialization">
              <EntryPreview id={item.entry.id} />
            </InspectionDisclosure>
          )}
          <InspectionDisclosure title="Discovery evidence">
            <Evidence id={item.id} />
          </InspectionDisclosure>
          <InspectionDisclosure title="Detailed references">
            <ReferenceView id={item.id} />
          </InspectionDisclosure>
        </div>
      </InspectionDisclosure>
    </div>
  );
}

export default function LogicalInspectionPage() {
  const { logicalId = '' } = useParams();
  const { state } = useLocation();
  const navigate = useNavigate();
  const query = useQuery({
    queryKey: ['logical-assets', logicalId],
    queryFn: ({ signal }) => logicalApi.detail(logicalId, signal),
  });
  return (
    <section className="inspection-room" aria-labelledby="inspection-title">
      <div className="inspection-heading">
        <h1 id="inspection-title">Inspection Room</h1>
        {state?.collectionReturn ? (
          <Button variant="secondary" onClick={() => navigate(-1)}>
            <ArrowLeft size={17} aria-hidden="true" /> Back to collection
          </Button>
        ) : (
          <ButtonLink to="/assets" variant="secondary">
            <ArrowLeft size={17} aria-hidden="true" /> Back to collection
          </ButtonLink>
        )}
      </div>
      <QueryView query={query} label="Loading reusable asset…">
        {(item) => <LogicalEntry key={item.id} item={item} />}
      </QueryView>
    </section>
  );
}
