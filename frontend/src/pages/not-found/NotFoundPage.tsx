import { Doodle } from '@/components/art';
import { ButtonLink } from '@/components/navigation/ButtonLink';

export default function NotFoundPage() {
  return (
    <section className="not-found" aria-labelledby="page-title">
      <p className="specimen-label">404 / a detour in the gallery</p>
      <div className="not-found__number" aria-hidden="true">
        4<Doodle kind="flower" />4
      </div>
      <h1 id="page-title">A little off the wall.</h1>
      <p>There’s no room at this address. Let’s find you a new way in.</p>
      <div className="control-row">
        <ButtonLink to="/">Back to Explore</ButtonLink>
        <ButtonLink to="/assets" variant="secondary">
          All Assets
        </ButtonLink>
      </div>
    </section>
  );
}
