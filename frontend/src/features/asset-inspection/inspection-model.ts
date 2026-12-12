import type {
  Asset,
  DependencyEdge,
  DependencyGraph,
  DependencyNode,
  JsonObject,
} from '@/types/api';

export function record(value: unknown): JsonObject {
  return value && typeof value === 'object' && !Array.isArray(value) ? (value as JsonObject) : {};
}

export function metadataStatus(asset: Asset) {
  const status = record(asset.metadata.unity_metadata).status;
  if (
    status === 'valid' ||
    status === 'missing' ||
    status === 'malformed' ||
    status === 'unsupported'
  )
    return status;
  return 'not_extracted';
}

export const metadataExplanations = {
  valid: 'ARCA extracted a Unity GUID and parsed the available sidecar fields.',
  missing: 'The index has no readable Unity sidecar for this asset.',
  malformed: 'The sidecar did not pass the metadata parser.',
  unsupported:
    'The extractor reported unsupported metadata. Some parsed fields may still be available.',
  not_extracted: 'The index has no recognized Unity metadata extraction result for this asset.',
};

const labels: Record<string, string> = {
  builtin: 'Built-in',
  not_extracted: 'Not extracted',
  not_scanned: 'Not scanned',
};

export function technicalLabel(value: string) {
  if (Object.hasOwn(labels, value)) return labels[value];
  const label = value.replaceAll('_', ' ');
  return label.charAt(0).toUpperCase() + label.slice(1);
}

export function scanStatus(scan: JsonObject) {
  return typeof scan.status === 'string' ? scan.status : 'not_scanned';
}

export function unresolved(status: string) {
  return status === 'missing' || status === 'ambiguous' || status === 'unresolved';
}

export function nodeName(node: DependencyNode) {
  return (
    node.asset?.name ??
    (node.resolution_status ? technicalLabel(node.resolution_status) + ' reference' : 'Reference')
  );
}

export function indexTraversal(graph: DependencyGraph) {
  const nodes = new Map(graph.nodes.map((node) => [node.id, node]));
  const outgoing = new Map<string, DependencyEdge[]>();
  const incoming = new Map<string, number>();
  for (const edge of graph.edges) {
    const list = outgoing.get(edge.source);
    if (list) list.push(edge);
    else outgoing.set(edge.source, [edge]);
    incoming.set(edge.target, (incoming.get(edge.target) ?? 0) + 1);
  }
  return {
    nodes,
    outgoing,
    incoming,
    cycleGroups: new Map(
      graph.cycles.flatMap((members, index) => members.map((id) => [id, index + 1] as const)),
    ),
  };
}

export type TraversalIndex = ReturnType<typeof indexTraversal>;
