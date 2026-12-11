import {
  useAssetDuplicates,
  useDependencies,
  useDependents,
  useDependencyGraph,
} from '@/hooks/useLibraryQueries';
import { QueryView } from '@/components/ui/QueryView';
import { Link } from 'react-router';
import type { DependencyPage } from '@/types/api';
function References({ data }: { data: DependencyPage }) {
  return (
    <>
      <p>
        {data.total.toLocaleString()} {data.direction}. Scan:{' '}
        {String(data.asset.scan.status ?? 'not_scanned')}.
      </p>
      <ul className="reference-list">
        {data.items.map((reference) => (
          <li key={reference.id}>
            {data.direction === 'dependents' ? (
              <Link to={`/assets/${reference.source.id}`}>{reference.source.name}</Link>
            ) : reference.target ? (
              <Link to={`/assets/${reference.target.id}`}>{reference.target.name}</Link>
            ) : (
              <code>{reference.referenced_guid}</code>
            )}{' '}
            — {reference.resolution_status}
          </li>
        ))}
      </ul>
      <p className="foundation-note">
        Showing up to {data.limit} references. {data.coverage_note}
      </p>
    </>
  );
}
export function AssetRelationships({ id }: { id: string }) {
  const duplicates = useAssetDuplicates(id, { limit: 10 });
  const dependencies = useDependencies(id, { limit: 10 });
  const dependents = useDependents(id, { limit: 10 });
  const graph = useDependencyGraph(id, { max_depth: 3, max_nodes: 100 });
  return (
    <div className="integration-sections">
      <section aria-label="Identical content">
        <h2>Identical content</h2>
        <QueryView query={duplicates}>
          {(data) => (
            <>
              <p>{data.total.toLocaleString()} other matching assets.</p>
              <ul className="reference-list">
                {data.items.map((asset) => (
                  <li key={asset.id}>
                    <Link to={`/assets/${asset.id}`}>{asset.name}</Link> · {asset.package.name}
                  </li>
                ))}
              </ul>
              <p className="foundation-note">{data.compatibility_note}</p>
            </>
          )}
        </QueryView>
      </section>
      <section aria-label="Direct dependencies">
        <h2>Direct dependencies</h2>
        <QueryView query={dependencies}>{(data) => <References data={data} />}</QueryView>
      </section>
      <section aria-label="Dependents">
        <h2>Dependents</h2>
        <QueryView query={dependents}>{(data) => <References data={data} />}</QueryView>
      </section>
      <section aria-label="Dependency graph data">
        <h2>Dependency graph data</h2>
        <QueryView query={graph}>
          {(data) => (
            <>
              <p>
                {data.nodes.length.toLocaleString()} nodes · {data.edges.length.toLocaleString()}{' '}
                edges ·{' '}
                {data.cycle_detected ? 'Cycles detected' : 'No cycles detected in this traversal'}.
              </p>
              <p className="foundation-note">
                Depth ≤ {data.max_depth}; nodes ≤ {data.max_nodes}.{' '}
                {data.truncated
                  ? `Truncated: ${data.limits_reached.join(', ')}.`
                  : 'Within requested limits.'}{' '}
                {data.coverage_note}
              </p>
              <details>
                <summary>Inspect graph JSON</summary>
                <pre className="api-json">{JSON.stringify(data, null, 2)}</pre>
              </details>
            </>
          )}
        </QueryView>
      </section>
    </div>
  );
}
