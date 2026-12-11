import { lazy, Suspense } from 'react';
import { Book, FramedPoster, MaterialSample, Pedestal } from '@/components/art';
import type { ColorTone } from '@/types/design-system';
import type { ExhibitArtifactKind } from './category-exhibits';
import { HoverVinyl } from './HoverVinyl';

const WebGLArtwork = lazy(() =>
  import('./WebGLArtwork').then((module) => ({ default: module.WebGLArtwork })),
);

function ModelView({ kind, active }: { kind: ExhibitArtifactKind; active: boolean }) {
  return (
    <Suspense fallback={null}>
      <WebGLArtwork kind={kind} active={active} />
    </Suspense>
  );
}

function Collectible({ tone, prefab = false }: { tone: ColorTone; prefab?: boolean }) {
  return prefab ? (
    <div className="prefab-miniature" data-tone={tone}>
      <span className="prefab-miniature__roof" />
      <span className="prefab-miniature__body">
        <i />
        <i />
        <i />
      </span>
      <span className="prefab-miniature__base" />
    </div>
  ) : (
    <svg className="collectible-figure" viewBox="0 0 200 230" role="img" aria-label="">
      <path d="M49 64 39 33l32 17m80 14 10-31-31 16" fill="var(--tone)" />
      <path d="m39 44 30 9m96 0-29 10" fill="none" stroke="var(--ink)" strokeWidth="9" />
      <path
        d="M57 76c0-29 19-47 44-47s44 18 44 47l20 51-22 35H57l-22-35z"
        fill="var(--tone)"
        stroke="var(--ink)"
        strokeWidth="9"
        strokeLinejoin="round"
      />
      <circle cx="82" cy="91" r="7" fill="var(--ink)" />
      <circle cx="120" cy="91" r="7" fill="var(--ink)" />
      <path
        d="M84 117q16 19 34 0"
        fill="none"
        stroke="var(--ink)"
        strokeWidth="7"
        strokeLinecap="round"
      />
      <path
        d="M65 160v39m70-39v39m-70 0h-8m78 0h8"
        stroke="var(--ink)"
        strokeWidth="12"
        strokeLinecap="round"
      />
      <path d="M86 147h29" stroke="var(--color-soft-black)" strokeWidth="5" />
    </svg>
  );
}

function Flipbook() {
  return (
    <div className="flipbook" aria-hidden="true">
      <div className="flipbook__spine" />
      {[0, 1, 2].map((frame) => (
        <div className="flipbook__frame" data-frame={frame} key={frame}>
          <span className="flipbook__sun">
            <i />
          </span>
          <span className="flipbook__runner" data-pose={frame}>
            <i className="flipbook__head" />
            <b className="flipbook__body" />
            <i className="flipbook__leg flipbook__leg--back" />
            <i className="flipbook__leg flipbook__leg--front" />
            <i className="flipbook__arm" />
          </span>
          <span className="flipbook__cloud" />
          <span className="flipbook__ground" />
          <span className="flipbook__frame-number">0{frame + 1}</span>
        </div>
      ))}
    </div>
  );
}

function Diorama() {
  return (
    <svg className="world-diorama" viewBox="0 0 460 280" aria-hidden="true">
      <path
        d="m26 202 203-119 206 121-204 102z"
        fill="var(--color-lavender)"
        stroke="var(--ink)"
        strokeWidth="7"
      />
      <path
        d="m26 202 205 104v-76L26 132z"
        fill="var(--color-turquoise)"
        stroke="var(--ink)"
        strokeWidth="7"
      />
      <path
        d="m231 230 204-110v83L231 306z"
        fill="var(--color-sunshine)"
        stroke="var(--ink)"
        strokeWidth="7"
      />
      <path
        d="m89 147 56-34 58 33-57 34z"
        fill="var(--color-hot-pink)"
        stroke="var(--ink)"
        strokeWidth="6"
      />
      <path
        d="M109 148v-63l36-21 38 21v63l-38 22z"
        fill="var(--color-hot-pink)"
        stroke="var(--ink)"
        strokeWidth="6"
      />
      <path d="M109 85 145 106l38-21m-38 21v85" fill="none" stroke="var(--ink)" strokeWidth="5" />
      <path
        d="m239 127 49-28 49 28-49 28z"
        fill="var(--color-comic-green)"
        stroke="var(--ink)"
        strokeWidth="6"
      />
      <path
        d="M239 127v-54l49-28 49 28v54l-49 28z"
        fill="var(--color-comic-green)"
        stroke="var(--ink)"
        strokeWidth="6"
      />
      <path d="M239 73 288 101l49-28m-49 28v55" fill="none" stroke="var(--ink)" strokeWidth="5" />
      <circle
        cx="357"
        cy="88"
        r="25"
        fill="var(--color-tangerine)"
        stroke="var(--ink)"
        strokeWidth="6"
      />
      <path
        d="m111 154 34 20 38-21v18l-38 22-34-20z"
        fill="var(--color-cherry-red)"
        stroke="var(--ink)"
        strokeWidth="4"
      />
      <path
        d="m123 121 11 7m16-7 11 7m-38 15 11 7m16-7 11 7"
        fill="none"
        stroke="var(--ink)"
        strokeWidth="3"
      />
      <path
        d="m271 70 17-10 17 10-17 10z"
        fill="var(--color-sunshine)"
        stroke="var(--ink)"
        strokeWidth="3"
      />
      <path
        d="M66 220q31-38 58-9t52-4m106 44q28-40 58-5"
        fill="none"
        stroke="var(--color-arcade-blue)"
        strokeWidth="8"
        strokeLinecap="round"
      />
      <circle
        cx="46"
        cy="151"
        r="15"
        fill="var(--color-comic-green)"
        stroke="var(--ink)"
        strokeWidth="4"
      />
      <circle
        cx="397"
        cy="169"
        r="18"
        fill="var(--color-lime-pop)"
        stroke="var(--ink)"
        strokeWidth="4"
      />
      <path
        d="m160 236 13-19 13 19m107 23 12-17 13 17"
        fill="var(--color-hot-pink)"
        stroke="var(--ink)"
        strokeWidth="4"
      />
    </svg>
  );
}

function DataBlocks({ tone }: { tone: ColorTone }) {
  return (
    <div className="data-blocks" data-tone={tone} aria-hidden="true">
      <span className="data-blocks__header">PROJECT DATA / 01</span>
      <span className="data-blocks__manifest">
        <i />
        <i />
        <i />
      </span>
      <span className="data-blocks__cube data-blocks__cube--one">
        <i />
      </span>
      <span className="data-blocks__cube data-blocks__cube--two">
        <i />
      </span>
      <span className="data-blocks__cube data-blocks__cube--three">
        <i />
      </span>
      <span className="data-blocks__dot" />
      <span className="data-blocks__connector data-blocks__connector--one" />
      <span className="data-blocks__connector data-blocks__connector--two" />
      <span className="data-blocks__tag">JSON · YAML · ASSET</span>
    </div>
  );
}

function MysteryBox({ tone }: { tone: ColorTone }) {
  return (
    <div className="mystery-art" data-tone={tone} aria-hidden="true">
      <span className="mystery-art__lid">
        <i />
        <b>ARCA POST / 08</b>
      </span>
      <span className="mystery-art__box">
        <b>?</b>
        <i />
        <small>OPEN WHEN CURIOUS</small>
      </span>
      <span className="mystery-art__glint">✦</span>
      <span className="mystery-art__sticker mystery-art__sticker--one">
        HANDLE
        <br />
        WITH CARE
      </span>
      <span className="mystery-art__sticker mystery-art__sticker--two">
        GOOD
        <br />
        STUFF!
      </span>
      <span className="mystery-art__tape" />
    </div>
  );
}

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
          <HoverVinyl title="The replay collection / Side A" />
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
  active = false,
}: {
  kind: ExhibitArtifactKind;
  name: string;
  tone: ColorTone;
  active?: boolean;
}) {
  switch (kind) {
    case 'book':
      return <Book title={name} tone={tone} />;
    case 'record':
      return <Turntable />;
    case 'collectible':
      return (
        <Pedestal title="Original ARCA robot collectible">
          <div className="webgl-model-slot">
            <span className="webgl-static-fallback" data-webgl-fallback>
              <Collectible tone={tone} />
            </span>
            <ModelView kind={kind} active={active} />
          </div>
        </Pedestal>
      );
    case 'prefab':
      return (
        <Pedestal title="Original ARCA miniature building">
          <div className="webgl-model-slot">
            <span className="webgl-static-fallback" data-webgl-fallback>
              <Collectible tone={tone} prefab />
            </span>
            <ModelView kind={kind} active={active} />
          </div>
        </Pedestal>
      );
    case 'flipbook':
      return <Flipbook />;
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
        <MaterialSample title="Garden-glaze material specimen" tone={tone} texture="dots">
          <div className="webgl-model-slot webgl-model-slot--material">
            <span className="webgl-static-fallback" data-webgl-fallback aria-hidden="true">
              <span className="material-shape" />
            </span>
            <ModelView kind={kind} active={active} />
          </div>
        </MaterialSample>
      );
    case 'shader':
      return (
        <MaterialSample
          title="Iridescent shader specimen"
          tone={tone}
          texture="stripes"
          className="shader-sample"
        >
          <div className="webgl-model-slot webgl-model-slot--material">
            <span className="webgl-static-fallback" data-webgl-fallback aria-hidden="true">
              <span className="shader-shape" />
            </span>
            <ModelView kind={kind} active={active} />
          </div>
        </MaterialSample>
      );
    case 'diorama':
      return (
        <div className="diorama-stage" data-active={active}>
          <span className="webgl-static-fallback" data-webgl-fallback aria-hidden="true">
            <Diorama />
          </span>
          <ModelView kind={kind} active={active} />
        </div>
      );
    case 'data-blocks':
      return <DataBlocks tone={tone} />;
    case 'mystery':
      return (
        <div className="mystery-stage" data-active={active}>
          <span className="webgl-static-fallback" data-webgl-fallback>
            <MysteryBox tone={tone} />
          </span>
          <ModelView kind={kind} active={active} />
        </div>
      );
  }
}
