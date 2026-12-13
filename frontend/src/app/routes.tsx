import { lazy } from 'react';
import { useRoutes } from 'react-router';
import { routeDefinitions } from '@/app/route-definitions';
import { AppLayout } from '@/layouts/AppLayout';

// Each screen has a separate import boundary. Studio artwork/fonts remain
// available without pulling the showcase component into every route's JS.
const pages = {
  explore: lazy(() => import('@/pages/explore/ExplorePage')),
  assets: lazy(() => import('@/pages/assets/AssetsPage')),
  inspection: lazy(() => import('@/pages/inspection/InspectionPage')),
  logicalInspection: lazy(() => import('@/pages/inspection/LogicalInspectionPage')),
  vault: lazy(() => import('@/pages/vault/VaultPage')),
  package: lazy(() => import('@/pages/vault/PackagePage')),
  workshop: lazy(() => import('@/pages/workshop/WorkshopPage')),
  collections: lazy(() => import('@/pages/collections/CollectionsPage')),
  studio: lazy(() =>
    import('@/pages/design-system/DesignSystemPage').then((module) => ({
      default: module.DesignSystemPage,
    })),
  ),
  notFound: lazy(() => import('@/pages/not-found/NotFoundPage')),
};

export function AppRoutes() {
  return useRoutes([
    {
      element: <AppLayout />,
      children: routeDefinitions.map((route) => {
        const Page = pages[route.page];
        return { path: route.path, element: <Page /> };
      }),
    },
  ]);
}
