import { ArrowRight, MoveUpRight } from 'lucide-react';
import { Link } from 'react-router';
import { Annotation, Book, Bookshelf, Doodle, FramedPoster, Sticker } from '@/components/art';
import { buttonClasses } from '@/components/ui/button-styles';
import { ExhibitionEnvironment, WallObject } from './ExhibitionEnvironment';
import { ArcadeCabinet } from './art/ArcadeCabinet';
import { PatchGuide } from './PatchGuide';
import { PixelFlower, ReusePrint } from './art/EntrancePrints';
import { LibraryTally } from './LibraryTally';
import { EXHIBITION } from './scene';
import { ExhibitionZone } from './ExhibitionZone';
import { CategoryExhibitions } from './CategoryExhibitions';
import { CollectionWorkshopZone } from './CollectionWorkshopZone';
import { JourneyLink } from './JourneyLink';
import { HoverVinyl } from './HoverVinyl';
import { EntranceCategoryLink } from './EntranceCategoryLink';

export function EntranceScene() {
  return (
    <ExhibitionEnvironment>
      <ExhibitionZone
        id="entrance"
        x={0}
        width={1600}
        labelledBy="entrance-title"
        className="entrance-zone"
      >
        <div className="entrance-edition" data-arrival>
          <Doodle kind="flower" className="edition-star" />
          ENTRANCE / 01
        </div>
        <WallObject
          id="identity"
          placement={{ x: 442, y: 112, width: 748 }}
          className="entrance-identity"
        >
          <h1 id="entrance-title" aria-label="ARCA!">
            <span aria-hidden="true">
              AR<span className="entrance-letter">C</span>A<span className="entrance-bang">!</span>
            </span>
          </h1>
          <p className="entrance-tagline">
            Old assets.
            <br />
            <span>New stories.</span>
          </p>
          <div className="entrance-scribble">
            <Annotation>Keep the good bits.</Annotation>
            <Doodle kind="arrow" />
          </div>
        </WallObject>

        <WallObject
          id="second-life-print"
          placement={{ x: 64, y: 163, width: 272, depth: 1.3, tilt: -7 }}
          className="entrance-print"
        >
          <FramedPoster title="ARCA editions / 001 — Second Life" tone="hot-pink">
            <ReusePrint />
          </FramedPoster>
          <span className="hanging-pin" aria-hidden="true" />
        </WallObject>
        <WallObject
          id="welcome-note"
          placement={{ x: 330, y: 348, width: 125, depth: 1.8, tilt: 12 }}
          className="entrance-replay-sticker"
        >
          <div data-float>
            <Sticker shape="round" tone="lime-pop">
              100%
              <br />
              REPLAY
              <br />
              VALUE
            </Sticker>
          </div>
        </WallObject>
        <WallObject
          id="pixel-flower"
          placement={{ x: 1170, y: 110, width: 100, depth: 2, tilt: 12 }}
          className="entrance-flower"
        >
          <div data-float>
            <PixelFlower />
          </div>
        </WallObject>

        <WallObject
          id="arcade"
          placement={{ x: 1250, y: 245, width: 283, depth: 1.5 }}
          className="entrance-cabinet"
        >
          <Link
            className="entrance-vault-action"
            to="/vault"
            aria-label="Open the Game Vault"
            title="Open the Game Vault"
          >
            <figure>
              <ArcadeCabinet />
              <figcaption>ENTER THE GAME VAULT</figcaption>
            </figure>
          </Link>
        </WallObject>
        <WallObject
          id="patch"
          placement={{ x: 1000, y: 641, width: 220, depth: 2 }}
          className="entrance-collectible"
        >
          <figure>
            <PatchGuide />
            <figcaption>
              <span>PATCH / THE IDEA KEEPER · TAP FOR A TIP</span>
            </figcaption>
          </figure>
        </WallObject>
        <WallObject
          id="shelf"
          placement={{ x: 78, y: 630, width: 360, depth: 1.2 }}
          className="entrance-shelf"
        >
          <Bookshelf title="ARCA editions">
            <EntranceCategoryLink
              slug="scripts"
              action="Browse scripts"
              className="entrance-book-action"
            >
              <Book title="Make it move" tone="lavender" number="01" />
            </EntranceCategoryLink>
            <EntranceCategoryLink
              slug="documentation"
              action="Browse documentation"
              className="entrance-book-action"
            >
              <Book title="Field notes" tone="comic-green" number="02" />
            </EntranceCategoryLink>
          </Bookshelf>
        </WallObject>
        <WallObject
          id="record"
          placement={{ x: 351, y: 580, width: 180, depth: 1.4, tilt: 10 }}
          className="entrance-record"
        >
          <EntranceCategoryLink
            slug="audio"
            action="Browse audio"
            className="entrance-record-action"
          >
            <HoverVinyl />
          </EntranceCategoryLink>
        </WallObject>

        <WallObject
          id="tiny-star"
          placement={{ x: 885, y: 623, width: 68, depth: 2.5, tilt: -8 }}
          className="entrance-tiny-star"
        >
          <Doodle kind="spark" />
        </WallObject>

        <WallObject
          id="start"
          placement={{ x: 548, y: 615, width: 420 }}
          className="entrance-start"
        >
          <JourneyLink
            target={EXHIBITION.wallAnchor}
            className={buttonClasses('primary', 'entrance-start-control')}
          >
            <span className="start-pixel" aria-hidden="true">
              ▶
            </span>{' '}
            Press Start <ArrowRight aria-hidden="true" size={25} />
          </JourneyLink>
          <LibraryTally />
          <Link className="entrance-direct-link" to="/assets">
            Or jump straight into All Assets <MoveUpRight size={15} aria-hidden="true" />
          </Link>
        </WallObject>
      </ExhibitionZone>
      <CategoryExhibitions />
      <CollectionWorkshopZone />
    </ExhibitionEnvironment>
  );
}
