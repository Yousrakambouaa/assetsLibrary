import { useMemo, useState } from 'react';
import type { DependencyGraph, DependencyNode } from '@/types/api';
import { Button } from '@/components/ui';
import { InspectionPager, RelatedAssetLink, StatusBadge } from './InspectionControls';
import {
  indexTraversal,
  nodeName,
  scanStatus,
  technicalLabel,
  type TraversalIndex,
} from './inspection-model';
import { ReferenceProvenance } from './ReferenceLists';

const nodesPerPage = 14;
const edgesPerPage = 12;

export function TraversalSummary({ graph }: { graph: DependencyGraph }) {
  const assets = graph.nodes.filter(
    (node) => node.kind === 'asset' && node.id !== graph.root_asset_id,
  );
  const incomplete = graph.nodes.filter(
    (node) => node.asset && scanStatus(node.asset.scan) !== 'scanned',
  ).length;
  return (
    <div className="inspection-traversal-summary">
      <p>
        {graph.nodes.length.toLocaleString()} nodes · {graph.edges.length.toLocaleString()} edges ·{' '}
        {assets.length.toLocaleString()} distinct referenced assets.
      </p>
      <p>
        {graph.cycle_detected
          ? graph.cycles.length.toLocaleString() + ' cyclic groups detected.'
          : 'No cycles detected in this traversal.'}{' '}
        {incomplete.toLocaleString()} asset nodes have partial, unsupported or otherwise incomplete
        scan coverage.
      </p>
      <p className={graph.truncated ? 'inspection-notice' : 'inspection-note'}>
        {graph.truncated
          ? 'Traversal truncated' +
            (graph.limits_reached.length ? ' at ' + graph.limits_reached.join(', ') : '') +
            '.'
          : 'Traversal stayed within the requested limits.'}{' '}
        Depth limit {graph.max_depth} · Node limit {graph.max_nodes.toLocaleString()} · Edge limit{' '}
        {graph.max_edges.toLocaleString()}.
      </p>
      <p className="inspection-note">{graph.coverage_note}</p>
    </div>
  );
}

export function TraversalNodeDetails({
  node,
  graph,
  index,
}: {
  node: DependencyNode;
  graph: DependencyGraph;
  index: TraversalIndex;
}) {
  const [page, setPage] = useState(0);
  const edges = index.outgoing.get(node.id) ?? [];
  const incoming = index.incoming.get(node.id) ?? 0;
  const terminalDepth = graph.truncated && node.depth >= graph.max_depth;
  return (
    <div className="inspection-node-detail">
      {node.asset ? (
        <div className="inspection-node-detail__identity">
          <RelatedAssetLink asset={node.asset} currentId={graph.root_asset_id} />
          <ReferenceProvenance asset={node.asset} />
          <span>
            Scan: <StatusBadge value={scanStatus(node.asset.scan)} />
          </span>
        </div>
      ) : (
        <div className="inspection-node-detail__identity">
          <StatusBadge value={node.resolution_status ?? 'unresolved'} />
          {node.referenced_guid && <code className="inspection-path">{node.referenced_guid}</code>}
        </div>
      )}
      <p>
        Depth {node.depth} · {incoming} incoming {incoming === 1 ? 'edge' : 'edges'}
        {incoming > 1 && ' · Repeated reference'}
        {index.cycleGroups.has(node.id) && ' · Cycle member'}.
      </p>
      {edges.length ? (
        <>
          <h4>Outgoing relationships</h4>
          <ul className="inspection-reference-list">
            {edges.slice(page * edgesPerPage, (page + 1) * edgesPerPage).map((edge) => {
              const target = index.nodes.get(edge.target);
              return (
                <li key={edge.id}>
                  <div className="inspection-reference__heading">
                    {target?.asset ? (
                      <RelatedAssetLink asset={target.asset} currentId={graph.root_asset_id} />
                    ) : (
                      <span>{target ? nodeName(target) : 'Reference'}</span>
                    )}
                    <StatusBadge value={edge.resolution_status} />
                  </div>
                  <div className="inspection-reference__facts">
                    {technicalLabel(edge.dependency_type)}
                    {edge.cyclic && <span>Cycle edge</span>}
                    <code>{edge.referenced_guid}</code>
                  </div>
                </li>
              );
            })}
          </ul>
          <InspectionPager
            label={nodeName(node) + ' outgoing relationships'}
            page={page}
            lastPage={Math.ceil(edges.length / edgesPerPage) - 1}
            onChange={setPage}
          />
        </>
      ) : (
        <p>
          {terminalDepth
            ? 'Outgoing relationships at this depth were outside the traversal limit.'
            : 'No outgoing relationships returned for this node.'}
        </p>
      )}
    </div>
  );
}

function TraversalRow({
  node,
  graph,
  index,
  onSelect,
}: {
  node: DependencyNode;
  graph: DependencyGraph;
  index: TraversalIndex;
  onSelect?: (node: DependencyNode) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const repeated = (index.incoming.get(node.id) ?? 0) > 1;
  return (
    <li>
      <details onToggle={(event) => setExpanded(event.currentTarget.open)}>
        <summary>
          <span className="inspection-depth">Depth {node.depth}</span> {nodeName(node)}
          {node.id === graph.root_asset_id && ' (current asset)'}
          {repeated && ' · Repeated'}
          {index.cycleGroups.has(node.id) && ' · Cycle'}
        </summary>
        {expanded && (
          <>
            {onSelect && (
              <Button
                variant="secondary"
                className="inspection-button--small"
                onClick={() => onSelect(node)}
              >
                Select on map
              </Button>
            )}
            <TraversalNodeDetails node={node} graph={graph} index={index} />
          </>
        )}
      </details>
    </li>
  );
}

export function TraversalList({
  graph,
  index,
  onSelect,
}: {
  graph: DependencyGraph;
  index: TraversalIndex;
  onSelect?: (node: DependencyNode) => void;
}) {
  const [page, setPage] = useState(0);
  const order = useMemo(() => graph.nodes.toSorted((a, b) => a.depth - b.depth), [graph.nodes]);
  const lastPage = Math.max(0, Math.ceil(order.length / nodesPerPage) - 1);
  const current = Math.min(page, lastPage);
  return (
    <>
      <ol className="inspection-traversal-list" aria-label="Dependency nodes by depth">
        {order.slice(current * nodesPerPage, (current + 1) * nodesPerPage).map((node) => (
          <TraversalRow key={node.id} node={node} graph={graph} index={index} onSelect={onSelect} />
        ))}
      </ol>
      <InspectionPager
        label="Dependency nodes"
        page={current}
        lastPage={lastPage}
        onChange={setPage}
      />
    </>
  );
}

export function RecursiveView({ graph }: { graph: DependencyGraph }) {
  const index = useMemo(() => indexTraversal(graph), [graph]);
  return (
    <>
      <TraversalSummary graph={graph} />
      {graph.edges.length === 0 && !graph.truncated && (
        <p>No recursive dependencies were detected.</p>
      )}
      <p className="inspection-note">
        Nodes are grouped by shortest detected depth. Expand a node to follow its outgoing
        relationships.
      </p>
      <TraversalList graph={graph} index={index} />
    </>
  );
}
