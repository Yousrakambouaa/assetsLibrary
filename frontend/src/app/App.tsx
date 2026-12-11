import { AppProviders } from '@/app/providers';
import { AppRoutes } from '@/app/routes';
import { ScrollHistoryRestoration } from './ScrollHistoryRestoration';

export function App() {
  return (
    <AppProviders>
      <ScrollHistoryRestoration />
      <AppRoutes />
    </AppProviders>
  );
}
