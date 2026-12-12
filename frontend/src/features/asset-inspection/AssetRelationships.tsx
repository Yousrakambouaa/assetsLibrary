import { useState } from 'react';
import { Button } from '@/components/ui';
import { QueryView } from '@/components/ui/QueryView';
import {
  useAssetDuplicates,
  useDependencies,
  useDependents,
  useDependencyGraph,
  useRecursiveDependencies,
} from '@/hooks/useLibraryQueries';
import { ApiError } from '@/services/api/client';
import type { Asset, AssetDuplicatePage, DependencyGraph, DependencyPage } from '@/types/api';
import { AssetUniverse } from './AssetUniverse';
import { InspectionDisclosure, InspectionPager, StatusBadge } from './InspectionControls';
import { metadataStatus, record, scanStatus, unresolved } from './inspection-model';
import { DependencyReferences, DuplicateMatches } from './ReferenceLists';
import { RecursiveView } from './TraversalContents';

const pageSize = 12;
const traversalLimits = { max_depth: 6, max_nodes: 120 };
type TraversalSource = 'recursive' | 'graph';

function ReuseSummary({
  asset,
  direct,
  duplicates,
  recursive,
}: {
  asset: Asset;
  direct?: DependencyPage;
  duplicates?: AssetDuplicatePage;
  recursive?: DependencyGraph;
}) {
  const scan = scanStatus(direct?.asset.scan ?? record(asset.metadata.dependency_scan));
  const unresolvedOnPage =
    direct?.items.filter((row) => unresolved(row.resolution_status)).length ?? 0;
  const unresolvedInTraversal = recursive?.edges.filter((edge) =>
    unresolved(edge.resolution_status),
  ).length;
  const completeDirect = direct && direct.offset === 0 && direct.items.length === direct.total;
  let directSummary = 'Direct reference evidence is unavailable.';
  if (direct) {
    if (direct.total === 0) directSummary = 'No direct dependencies detected.';
    else if (unresolvedOnPage > 0)
      directSummary =
        unresolvedOnPage.toLocaleString() +
        (completeDirect
          ? ' unresolved direct references.'
          : ' unresolved direct references on the displayed page.');
    else if (
      completeDirect &&
      direct.items.every(
        (row) => row.resolution_status === 'resolved' || row.resolution_status === 'builtin',
      )
    ) {
      directSummary = 'All detected direct references resolved or recognized as built-in.';
    } else directSummary = 'See the direct reference pages for resolution status.';
  }
  return (
    <section className="inspection-panel inspection-evidence" aria-labelledby="reuse-evidence">
      <h2 id="reuse-evidence">Reuse evidence</h2>
      <dl>
        <div>
          <dt>Direct references</dt>
          <dd>{direct?.total.toLocaleString() ?? '—'}</dd>
        </div>
        <div>
          <dt>Recursive references returned</dt>
          <dd>
            {recursive
              ? recursive.edges.length.toLocaleString() +
                (recursive.truncated ? ' · truncated' : '')
              : 'Open a traversal view'}
          </dd>
        </div>
        <div>
          <dt>Other identical files</dt>
          <dd>
            {asset.sha256 ? (duplicates?.total.toLocaleString() ?? '—') : 'Fingerprint unavailable'}
          </dd>
        </div>
        <div>
          <dt>Metadata</dt>
          <dd>
            <StatusBadge value={metadataStatus(asset)} />
          </dd>
        </div>
        <div>
          <dt>Dependency scan</dt>
          <dd>
            <StatusBadge value={scan} />
          </dd>
        </div>
      </dl>
      <p>
        {directSummary}
        {unresolvedInTraversal !== undefined &&
          ' ' +
            unresolvedInTraversal.toLocaleString() +
            ' unresolved references returned by traversal.'}
      </p>
      {scan !== 'scanned' && (
        <p className="inspection-notice">
          The index reports incomplete scan coverage for this asset.
        </p>
      )}
      <p className="inspection-note">
        This evidence describes indexed references and file content. Runtime and binary references,
        scripts, external packages and render-pipeline requirements may need separate checks.
      </p>
    </section>
  );
}

export function AssetRelationships({ asset }: { asset: Asset }) {
  const [directPage, setDirectPage] = useState(0);
  const [duplicatesPage, setDuplicatesPage] = useState(0);
  const [dependentsPage, setDependentsPage] = useState(0);
  const [loadDependents, setLoadDependents] = useState(false);
  const [traversalSource, setTraversalSource] = useState<TraversalSource>();
  const [useServerLimits, setUseServerLimits] = useState(false);
  const direct = useDependencies(asset.id, { offset: directPage * pageSize, limit: pageSize });
  const duplicates = useAssetDuplicates(asset.sha256 ? asset.id : undefined, {
    offset: duplicatesPage * pageSize,
    limit: pageSize,
  });
  const dependents = useDependents(loadDependents ? asset.id : undefined, {
    offset: dependentsPage * pageSize,
    limit: pageSize,
  });
  const limits = useServerLimits ? {} : traversalLimits;
  const recursive = useRecursiveDependencies(
    traversalSource === 'recursive' ? asset.id : undefined,
    limits,
  );
  const graph = useDependencyGraph(traversalSource === 'graph' ? asset.id : undefined, limits);
  const traversal = traversalSource === 'graph' ? graph : recursive;

  function openTraversal(source: TraversalSource) {
    // Both endpoints expose the same traversal. Keep the first successful snapshot for both views.
    setTraversalSource((current) =>
      current && (!traversal.isError || traversal.data) ? current : source,
    );
  }

  const serverLimitsAvailable =
    !useServerLimits && traversal.error instanceof ApiError && traversal.error.status === 422;
  const lastPage = (total: number | undefined, page: number) =>
    total === undefined ? page : Math.max(0, Math.ceil(total / pageSize) - 1);

  return (
    <>
      <ReuseSummary
        asset={asset}
        direct={direct.data}
        duplicates={duplicates.data}
        recursive={traversal.data}
      />
      <div className="inspection-relationship-grid">
        <section className="inspection-panel" aria-labelledby="inspection-direct">
          <h2 id="inspection-direct">Direct dependencies</h2>
          <div className="inspection-panel__body">
            <QueryView query={direct} label="Loading direct references…">
              {(data) => <DependencyReferences data={data} />}
            </QueryView>
            <InspectionPager
              label="Direct dependencies"
              page={directPage}
              lastPage={lastPage(direct.data?.total, directPage)}
              onChange={setDirectPage}
            />
          </div>
        </section>

        <section className="inspection-panel" aria-labelledby="inspection-duplicates">
          <h2 id="inspection-duplicates">Identical content</h2>
          <div className="inspection-panel__body">
            {asset.sha256 ? (
              <>
                <QueryView query={duplicates} label="Loading matching fingerprints…">
                  {(data) => <DuplicateMatches data={data} />}
                </QueryView>
                <InspectionPager
                  label="Duplicate matches"
                  page={duplicatesPage}
                  lastPage={lastPage(duplicates.data?.total, duplicatesPage)}
                  onChange={setDuplicatesPage}
                />
              </>
            ) : (
              <p>Duplicate inspection is unavailable until a SHA-256 fingerprint exists.</p>
            )}
          </div>
        </section>
      </div>

      <InspectionDisclosure title="Dependents" onOpen={() => setLoadDependents(true)}>
        <div className="inspection-panel__body">
          <QueryView query={dependents} label="Loading incoming references…">
            {(data) => <DependencyReferences data={data} />}
          </QueryView>
          <InspectionPager
            label="Dependents"
            page={dependentsPage}
            lastPage={lastPage(dependents.data?.total, dependentsPage)}
            onChange={setDependentsPage}
          />
        </div>
      </InspectionDisclosure>

      <InspectionDisclosure
        title="Recursive dependencies"
        onOpen={() => openTraversal('recursive')}
      >
        <div className="inspection-panel__body">
          <QueryView query={traversal} label="Loading bounded traversal…">
            {(data) => <RecursiveView graph={data} />}
          </QueryView>
          {serverLimitsAvailable && (
            <Button variant="secondary" onClick={() => setUseServerLimits(true)}>
              Use server traversal limits
            </Button>
          )}
        </div>
      </InspectionDisclosure>

      <InspectionDisclosure title="Asset Universe" onOpen={() => openTraversal('graph')}>
        <div className="inspection-panel__body">
          <QueryView query={traversal} label="Loading the dependency map…">
            {(data) => <AssetUniverse graph={data} />}
          </QueryView>
          {serverLimitsAvailable && (
            <Button variant="secondary" onClick={() => setUseServerLimits(true)}>
              Use server map limits
            </Button>
          )}
        </div>
      </InspectionDisclosure>
    </>
  );
}
