import { ArrowDown, ArrowRight } from 'lucide-react';
import { JourneyLink } from './JourneyLink';
import { ZONES } from './scene';
export function JourneyProgress() {
  return (
    <nav className="journey-guidance" aria-label="Exhibition journey">
      <p className="journey-direction">
        <ArrowDown aria-hidden="true" size={15} />
        <span>Scroll to explore</span>
        <ArrowRight aria-hidden="true" size={17} />
      </p>
      <div
        className="journey-meter"
        role="progressbar"
        aria-label="Exhibition progress"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={0}
      >
        <span data-journey-fill />
      </div>
      <div className="journey-stops">
        {ZONES.map((zone, index) => (
          <JourneyLink target={zone.id} key={zone.id}>
            <span aria-hidden="true">0{index + 1}</span> {zone.label}
          </JourneyLink>
        ))}
      </div>
    </nav>
  );
}
