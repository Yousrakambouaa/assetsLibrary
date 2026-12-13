export const routeDefinitions = [
  { path: '/', title: 'Explore', page: 'explore' },
  { path: '/assets', title: 'Full Collection', page: 'assets' },
  { path: '/assets/logical/:logicalId', title: 'Inspection Room', page: 'logicalInspection' },
  { path: '/assets/:assetId', title: 'Inspection Room', page: 'inspection' },
  { path: '/vault', title: 'Game Vault', page: 'vault' },
  { path: '/vault/:packageId', title: 'Package contents', page: 'package' },
  { path: '/workshop', title: 'Workshop', page: 'workshop' },
  { path: '/collections', title: 'Saved collections', page: 'collections' },
  { path: '/studio-studies', title: 'Studio studies', page: 'studio' },
  { path: '*', title: 'Off the map', page: 'notFound' },
] as const;

export const primaryLinks = [
  { to: '/', label: 'Explore', end: true },
  { to: '/vault', label: 'Vault', end: false },
  { to: '/assets', label: 'All Assets', end: false },
] as const;
