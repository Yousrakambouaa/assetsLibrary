import { PageFoundation } from '@/components/navigation/PageFoundation';
import { HealthChecks } from '@/features/validation/HealthChecks';

export default function WorkshopPage() {
  return (
    <PageFoundation title="Workshop" room="Make room for what’s next">
      <p>Imports and future reuse workflows will start here.</p>
      <p className="foundation-note">
        This is the Workshop page foundation. Uploads, integration and exports are not connected
        yet.
      </p>
      <HealthChecks />
    </PageFoundation>
  );
}
