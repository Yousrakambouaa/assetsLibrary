import { useBackendHealth, useDatabaseHealth } from '@/hooks/useLibraryQueries';
import { QueryView } from '@/components/ui/QueryView';
export function HealthChecks() {
  const backend = useBackendHealth();
  const database = useDatabaseHealth();
  return (
    <section className="integration-status" aria-label="Library connection">
      <h2>Library connection</h2>
      <QueryView query={backend} label="Checking backend…">
        {(data) => <p>Backend: {data.status}</p>}
      </QueryView>
      <QueryView query={database} label="Checking database…">
        {(data) => <p>PostgreSQL: {data.database}</p>}
      </QueryView>
    </section>
  );
}
