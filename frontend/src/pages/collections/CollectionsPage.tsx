import { PageFoundation } from '@/components/navigation/PageFoundation';

export default function CollectionsPage() {
  return (
    <PageFoundation title="Saved collections" room="Good things, kept together">
      <p>A place to gather the pieces that belong in your next story.</p>
      <p className="foundation-note">
        Collection loading and saving will be connected in a later task. Nothing is saved by this
        foundation.
      </p>
    </PageFoundation>
  );
}
