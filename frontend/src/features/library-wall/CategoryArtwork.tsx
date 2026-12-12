import { Book, FramedPoster, MaterialSample, Pedestal } from '@/components/art';
import type { ColorTone } from '@/types/design-system';
import type { ExhibitArtifactKind } from './category-exhibits';
import { VinylRecord } from '@/components/art';
import {
  Collectible,
  Diorama,
  FolderArchive,
  MaterialTiles,
  MiniatureHouse,
  MotionDesk,
  Parcel,
} from './ExhibitionIllustrations';
import './illustrations.css';

function Turntable() {
  return (
    <div className="record-installation" aria-hidden="true">
      <div className="record-installation__backline">
        <span className="record-sleeve record-sleeve--sunshine">
          <i>
            ARCA
            <br />
            SOUND
            <br />
            ARCHIVE
          </i>
        </span>
        <span className="record-sleeve record-sleeve--pink">
          <i>
            PRESS
            <br />
            PLAY!
          </i>
        </span>
        <span className="record-speaker">
          <i />
          <b />
          <i />
        </span>
      </div>
      <div className="turntable-deck">
        <div className="turntable-deck__buttons">
          <i />
          <i />
          <i />
          <b>33⅓</b>
        </div>
        <div className="turntable-platter">
          <VinylRecord title="The replay collection / Side A" tone="cherry-red" />
        </div>
        <span className="turntable-arm">
          <i />
        </span>
        <span className="turntable-deck__edge" />
      </div>
      <div className="record-cassette">
        <i />
        <b>PLAY AGAIN / 01</b>
      </div>
    </div>
  );
}

export function CategoryArtwork({
  kind,
  name,
  tone,
}: {
  kind: ExhibitArtifactKind;
  name: string;
  tone: ColorTone;
}) {
  switch (kind) {
    case 'book':
      return <Book title={name} tone={tone} />;
    case 'record':
      return <Turntable />;
    case 'collectible':
      return (
        <Pedestal title="ARCA robot and slime companion">
          <Collectible />
        </Pedestal>
      );
    case 'prefab':
      return (
        <Pedestal title="Miniature workshop cottage">
          <MiniatureHouse />
        </Pedestal>
      );
    case 'flipbook':
      return <MotionDesk />;
    case 'print':
      return (
        <FramedPoster title="An original color and texture study" tone={tone}>
          <div className="texture-print">
            <span />
            <span />
            <i />
            <b>
              MAKE
              <br />A SCENE
            </b>
          </div>
        </FramedPoster>
      );
    case 'type-poster':
      return (
        <FramedPoster title="An original type specimen" tone={tone}>
          <div className="type-specimen">
            <span>Aa</span>
            <b>
              TYPE
              <br />
              SPEAKS.
            </b>
            <i>ABCDEFGHIJKLMNOPQRSTUVWXYZ</i>
          </div>
        </FramedPoster>
      );
    case 'interface':
      return (
        <FramedPoster title="An original interface composition" tone={tone}>
          <div className="interface-specimen">
            <span className="interface-specimen__bar">
              <i />
              <i />
              <i />
            </span>
            <span className="interface-specimen__screen">
              <b>PLAY</b>
              <i />
            </span>
            <span className="interface-specimen__controls">
              <i />
              <i />
              <i />
              <i />
            </span>
          </div>
        </FramedPoster>
      );
    case 'material':
      return (
        <MaterialSample title="Glaze, terrazzo and timber" tone={tone} texture="dots">
          <MaterialTiles />
        </MaterialSample>
      );
    case 'shader':
      return (
        <MaterialSample title="Iridescent and reflective finishes" tone={tone} texture="stripes">
          <MaterialTiles iridescent />
        </MaterialSample>
      );
    case 'diorama':
      return <Diorama />;
    case 'data-blocks':
      return <FolderArchive />;
    case 'mystery':
      return <Parcel />;
  }
}
