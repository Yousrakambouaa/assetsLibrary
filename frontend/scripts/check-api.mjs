/** Read-only live verification. Never imports archives or calls write endpoints. */
import { fileURLToPath } from 'node:url';
import { loadEnv } from 'vite';

const directory = fileURLToPath(new URL('../', import.meta.url));
const settings = loadEnv('development', directory, 'VITE_');
const base = (
  process.env.VITE_API_BASE_URL ||
  settings.VITE_API_BASE_URL ||
  'http://localhost:8000/api/v1'
).replace(/\/+$/, '');
async function get(path) {
  const response = await fetch(base + path, {
    signal: AbortSignal.timeout(30_000),
    headers: { Accept: 'application/json' },
  });
  if (!response.ok) throw new Error(`HTTP ${response.status} at ${path}`);
  return response.json();
}
async function allPages(path) {
  const items = [];
  for (let offset = 0; ; offset += 100) {
    const data = await get(`${path}?offset=${offset}&limit=100`);
    items.push(...data.items);
    if (offset + data.items.length >= data.total) return items;
    if (!data.items.length) throw new Error('Pagination stopped before the reported total.');
  }
}
try {
  const health = await get('/health');
  const [database, categories, assets, facets, packages, projects, duplicates] = await Promise.all([
    get('/health/db'),
    get('/categories'),
    get('/assets?limit=1'),
    get('/assets/facets?facet_limit=100'),
    allPages('/packages'),
    get('/projects?limit=1'),
    get('/assets/duplicates?limit=1&member_limit=1'),
  ]);
  const report = {
    backend: health.status,
    database: database.database,
    assets: assets.total,
    categories: categories.length,
    facetAssets: facets.total_assets,
    projects: projects.total,
    duplicateGroups: duplicates.total,
    packages: packages.map((item) => ({
      id: item.id,
      name: item.name,
      status: item.import_status,
      indexedAssets: item.total_assets,
    })),
  };
  if (assets.total !== facets.total_assets)
    throw new Error('Listing/facet totals differ; retry with a stable library.');
  const first = assets.items[0];
  if (first) {
    const [detail, direct, recursive, dependents, graph, matches] = await Promise.all([
      get(`/assets/${first.id}`),
      get(`/assets/${first.id}/dependencies?limit=1`),
      get(`/assets/${first.id}/dependencies/recursive?max_depth=2&max_nodes=100`),
      get(`/assets/${first.id}/dependents?limit=1`),
      get(`/assets/${first.id}/dependency-graph?max_depth=2&max_nodes=100`),
      get(`/assets/${first.id}/duplicates?limit=1`),
    ]);
    report.sample = {
      id: detail.id,
      name: detail.name,
      directReferences: direct.total,
      dependents: dependents.total,
      matchingAssets: matches.total,
      recursiveNodes: recursive.nodes.length,
      graphEdges: graph.edges.length,
      graphTruncated: graph.truncated,
    };
  }
  if (process.argv.includes('--dependencies')) {
    // No aggregate dependency endpoint exists. Sum each source's exact persisted
    // dependency-page total, with bounded concurrency and no recursive double count.
    let references = 0;
    let assetsChecked = 0;
    for (const item of packages) {
      for (let offset = 0; ; offset += 100) {
        const contents = await get(`/packages/${item.id}/assets?offset=${offset}&limit=100`);
        for (let start = 0; start < contents.items.length; start += 4) {
          const totals = await Promise.all(
            contents.items
              .slice(start, start + 4)
              .map(async (asset) => (await get(`/assets/${asset.id}/dependencies?limit=1`)).total),
          );
          references += totals.reduce((sum, value) => sum + value, 0);
          assetsChecked += totals.length;
        }
        if (offset + contents.items.length >= contents.total) break;
        if (!contents.items.length) throw new Error('Package contents pagination stopped early.');
      }
    }
    report.dependencies = {
      records: references,
      assetsChecked,
      method: 'Sum of direct dependency totals per asset; use a stable library.',
    };
  } else
    report.dependencies = {
      records: null,
      note: 'Run with --dependencies for the exact persisted-reference total; this makes one bounded read per asset.',
    };
  console.log(JSON.stringify(report, null, 2));
} catch (error) {
  console.error(
    `Live API verification failed: ${error.cause?.code || error.message}. Start the existing backend and check VITE_API_BASE_URL/CORS. No library writes were attempted.`,
  );
  process.exitCode = 1;
}
