import { Link } from 'react-router';
import { ArrowRight, Upload } from 'lucide-react';
import {
  Book,
  Bookshelf,
  FramedPoster,
  LoopSculpture,
  MaterialSample,
  Pedestal,
  Doodle,
} from '@/components/art';
import { buttonClasses } from '@/components/ui/button-styles';
import { ExhibitionZone } from './ExhibitionZone';
import { WallObject } from './ExhibitionEnvironment';

export function WallStudies() {
  return (
    <ExhibitionZone
      id="library-wall"
      x={1600}
      width={1600}
      labelledBy="threshold-title"
      className="wall-studies-zone"
    >
      <WallObject
        id="wall-title"
        placement={{ x: 90, y: 120, width: 520 }}
        className="zone-heading"
      >
        <p className="zone-edition">02 / EXHIBITION STUDIES</p>
        <h2 id="threshold-title">The Library Wall</h2>
        <p>
          Category exhibitions are taking shape.
          <br />A few object studies, while we build.
        </p>
        <Link to="/assets">
          Browse real assets <ArrowRight aria-hidden="true" size={18} />
        </Link>
      </WallObject>
      <WallObject
        id="study-books"
        placement={{ x: 130, y: 550, width: 540, tilt: -2 }}
        className="study-books"
      >
        <Bookshelf title="Original book studies / future category display">
          <Book title="World building" tone="turquoise" />
          <Book title="Surface stories" tone="sunshine" number="02" />
          <Book title="Sound on" tone="hot-pink" number="03" />
        </Bookshelf>
      </WallObject>
      <WallObject
        id="study-print"
        placement={{ x: 790, y: 155, width: 345, tilt: 5 }}
        className="study-poster"
      >
        <FramedPoster title="Original print study / layers of possibility" tone="lavender">
          <p className="study-print-edition">ARCA / OBJECT STUDY</p>
          <Doodle kind="flower" />
          <strong>
            MAKE
            <br />
            ROOM.
          </strong>
          <span>FOR ANOTHER IDEA.</span>
        </FramedPoster>
      </WallObject>
      <WallObject
        id="study-material"
        placement={{ x: 700, y: 650, width: 230, tilt: -8 }}
        className="study-material"
      >
        <MaterialSample title="Original material study" tone="lime-pop" texture="dots" />
      </WallObject>
      <WallObject
        id="study-sculpture"
        placement={{ x: 1190, y: 475, width: 270 }}
        className="study-sculpture"
      >
        <Pedestal title="Original looping sculpture">
          <LoopSculpture />
        </Pedestal>
      </WallObject>
    </ExhibitionZone>
  );
}
export function CollectionWorkshopZone() {
  return (
    <ExhibitionZone
      id="collection-workshop"
      x={3200}
      width={1600}
      labelledBy="collection-zone-title"
      className="collection-workshop-zone"
    >
      <WallObject
        id="collection-entry"
        placement={{ x: 120, y: 160, width: 635 }}
        className="collection-portal"
      >
        <div className="painted-portal" data-tone="turquoise">
          <p className="zone-edition">03 / THE COLLECTION</p>
          <h2 id="collection-zone-title">
            All the
            <br />
            good bits.
          </h2>
          <p>
            The Full Collection is open.
            <br />
            Find something for your next story.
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
            Visit the existing Workshop.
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
