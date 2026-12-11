import { Link } from 'react-router';
import { ArrowRight, Upload } from 'lucide-react';
import { Doodle } from '@/components/art';
import { buttonClasses } from '@/components/ui/button-styles';
import { ExhibitionZone } from './ExhibitionZone';
import { WallObject } from './ExhibitionEnvironment';
import { EXHIBITION_AREAS } from './scene';

const area = EXHIBITION_AREAS.find((item) => item.id === 'collection-workshop')!;

export function CollectionWorkshopZone() {
  return (
    <ExhibitionZone
      id={area.id}
      x={area.x}
      width={area.width}
      labelledBy="collection-zone-title"
      className="collection-workshop-zone"
    >
      <WallObject
        id="collection-entry"
        placement={{ x: 120, y: 160, width: 635 }}
        className="collection-portal"
      >
        <div className="painted-portal" data-tone="turquoise">
          <p className="zone-edition">THE WHOLE COLLECTION</p>
          <h2 id="collection-zone-title">
            All the
            <br />
            good bits.
          </h2>
          <p>
            Find something
            <br />
            for your next story.
          </p>
          <Link className={buttonClasses('primary')} to="/assets">
            Full Collection <ArrowRight aria-hidden="true" size={20} />
          </Link>
          <Doodle kind="spark" />
        </div>
      </WallObject>
      <WallObject
        id="workshop-entry"
        placement={{ x: 920, y: 235, width: 500 }}
        className="workshop-portal"
      >
        <div className="painted-portal" data-tone="sunshine">
          <p className="zone-edition">THE WORKSHOP</p>
          <div className="workshop-mark" aria-hidden="true">
            <Upload size={70} />
          </div>
          <h3>
            Room for
            <br />
            what’s next.
          </h3>
          <p>
            Make a new story.
            <br />
            Import tools are coming later.
          </p>
          <Link className={buttonClasses('secondary')} to="/workshop">
            Open Workshop <ArrowRight aria-hidden="true" size={20} />
          </Link>
        </div>
      </WallObject>
    </ExhibitionZone>
  );
}
