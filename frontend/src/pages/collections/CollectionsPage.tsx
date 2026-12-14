import { EmptyState } from '@/components/ui';
import { Link } from 'react-router';
import { PageFoundation } from '@/components/navigation/PageFoundation';

export default function CollectionsPage() {
  return (
    <PageFoundation title="Saved collections" room="Good things, kept together">
      <EmptyState
        title="No saved collections"
        description="Saving collections is planned for a later release."
      />
      <Link to="/assets">Browse Full Collection</Link>
    </PageFoundation>
  );
}
