import { ArrowUpRight, Bookmark, Check, MoveUpRight, Sparkles } from 'lucide-react';
import { useState } from 'react';
import { Wordmark } from '@/components/brand/Wordmark';
import { CategoryLabel } from '@/components/brand/CategoryLabel';
import {
  Annotation,
  Book,
  Bookshelf,
  Doodle,
  FramedPoster,
  LoopSculpture,
  MaterialSample,
  Pedestal,
  Sticker,
  VinylRecord,
} from '@/components/art';
import {
  Button,
  Drawer,
  EmptyState,
  ErrorState,
  IconButton,
  LoadingIndicator,
  Modal,
  SearchInput,
  Tooltip,
} from '@/components/ui';
import { CATEGORY_VISUALS, type CategorySlug } from '@/features/asset-library/category-visuals';
import { type ColorTone } from '@/types/design-system';
import tokenSource from '@/styles/tokens.css?raw';

const colors: { name: string; tone: ColorTone }[] = [
  { name: 'Gallery White', tone: 'gallery-white' },
  { name: 'Soft Black', tone: 'soft-black' },
  { name: 'Bubblegum', tone: 'bubblegum' },
  { name: 'Hot Pink', tone: 'hot-pink' },
  { name: 'Sunshine', tone: 'sunshine' },
  { name: 'Turquoise', tone: 'turquoise' },
  { name: 'Lime Pop', tone: 'lime-pop' },
  { name: 'Tangerine', tone: 'tangerine' },
  { name: 'Lavender', tone: 'lavender' },
  { name: 'Arcade Blue', tone: 'arcade-blue' },
  { name: 'Comic Green', tone: 'comic-green' },
  { name: 'Cherry Red', tone: 'cherry-red' },
];

function SectionHeading({
  number,
  eyebrow,
  title,
  description,
}: {
  number: string;
  eyebrow: string;
  title: string;
  description?: string;
}) {
  return (
    <div className="study-heading">
      <p className="specimen-label">
        <span>{number}</span> / {eyebrow}
      </p>
      <h2>{title}</h2>
      {description && <p className="study-heading__description">{description}</p>}
    </div>
  );
}

export function DesignSystemPage() {
  const [search, setSearch] = useState('');
  const [saved, setSaved] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [feedback, setFeedback] = useState('');

  return (
    <>
      <div className="studio-page">
        <div className="studio-masthead">
          <Wordmark />
          <p className="specimen-label">
            Studio studies <span className="edition-dot" aria-hidden="true" /> Vol. 01
          </p>
          <span className="masthead-note">A work in play.</span>
        </div>

        <div className="studio-studies-content">
          <section className="studio-hero" aria-labelledby="studio-title">
            <div className="studio-hero__copy">
              <p className="specimen-label">An identity with room to play</p>
              <h1 id="studio-title">
                Old assets.
                <br />
                <span>New stories.</span>
              </h1>
              <p className="studio-hero__intro">
                A home for the things you’ve made.
                <br />
                And everything they could become.
              </p>
              <div className="hero-footnote">
                <Doodle kind="arrow" />
                <Annotation>Keep the good bits.</Annotation>
              </div>
            </div>
            <div className="studio-hero__composition">
              <FramedPoster title="Fig. 01 — A second life, in full color." className="hero-poster">
                <p className="poster-edition">ARCA! / OPEN TO POSSIBILITY</p>
                <Doodle kind="flower" className="poster-flower" />
                <strong className="poster-statement">
                  MAKE
                  <br />
                  SOMETHING
                  <br />
                  <span>AGAIN.</span>
                </strong>
                <div className="poster-bottom">
                  <span>REMIX. REPLAY. REIMAGINE.</span>
                  <ArrowUpRight aria-hidden="true" />
                </div>
              </FramedPoster>
              <Sticker tone="sunshine" className="hero-sticker">
                GOOD IDEAS
                <br />
                DESERVE
                <br />A REPLAY
              </Sticker>
              <Doodle kind="spark" className="hero-spark" />
            </div>
          </section>

          <section className="studio-section palette-study" aria-label="Color studies">
            <div className="study-topline">
              <SectionHeading number="01" eyebrow="The palette" title="A little louder, please." />
              <Annotation>Not afraid of a little color.</Annotation>
            </div>
            <ul className="palette-strip">
              {colors.map(({ name, tone }, index) => {
                const hex = tokenSource
                  .match(new RegExp(`--color-${tone}:\\s*(#[a-fA-F0-9]{6})`))?.[1]
                  ?.toUpperCase();
                return (
                  <li key={tone} className="color-swatch" data-tone={tone}>
                    <span className="color-swatch__number">0{index + 1}</span>
                    <span className="color-swatch__name">{name}</span>
                    <code>{hex}</code>
                  </li>
                );
              })}
            </ul>
            <p className="study-caption">
              Studio Mist, saturated ink and a little printed mischief. Twelve colors, ready to
              play.
            </p>
          </section>

          <section className="studio-section type-study" aria-label="Typography studies">
            <SectionHeading
              number="02"
              eyebrow="The voices"
              title="Six voices. One curious mind."
            />
            <div className="type-board">
              <div className="type-display">
                <span className="specimen-label">01 / Bowlby One SC</span>
                <p>
                  Big ideas.
                  <br />
                  <span>Odd shapes.</span>
                </p>
                <p className="type-role">Exhibition titles & posters · 400</p>
              </div>
              <div className="type-support">
                <div className="type-specimen">
                  <span className="specimen-label">Pixelify Sans / the arcade detail</span>
                  <p className="pixel-specimen">INSERT A NEW IDEA.</p>
                  <p className="type-role">
                    Selective edition labels. Never a substitute for technical data.
                  </p>
                </div>
                <div className="type-specimen">
                  <span className="specimen-label">Bricolage Grotesque / the supporting voice</span>
                  <p className="secondary-specimen">Room for another idea.</p>
                </div>
                <div className="type-specimen">
                  <span className="specimen-label">02 / Space Grotesk</span>
                  <p className="interface-specimen">
                    A place for every
                    <br />
                    happy accident.
                  </p>
                  <p className="type-role">The everyday voice. Clear, warm, useful.</p>
                </div>
                <div className="type-specimen type-hand">
                  <span className="specimen-label">03 / Permanent Marker</span>
                  <Annotation>Make room for the unexpected!</Annotation>
                </div>
                <div className="type-specimen">
                  <span className="specimen-label">04 / JetBrains Mono</span>
                  <p className="mono-specimen">
                    mesh_042.fbx
                    <br />
                    <span>2.4 MB / 8,192 vertices</span>
                  </p>
                </div>
              </div>
            </div>
          </section>

          <section className="studio-section" aria-label="Component studies">
            <div className="study-topline">
              <SectionHeading
                number="03"
                eyebrow="The little things"
                title="Useful can have personality."
                description="Things to press, type into, label and leave a note on."
              />
              <Doodle kind="loop" />
            </div>
            <div className="component-bench">
              <div className="component-bench__controls">
                <p className="specimen-label">Buttons / go on, give them a try</p>
                <div className="control-row">
                  <Button onClick={() => setModalOpen(true)}>
                    Make something <MoveUpRight aria-hidden="true" size={18} />
                  </Button>
                  <Button variant="secondary" onClick={() => setDrawerOpen(true)}>
                    Take a closer look
                  </Button>
                  <Tooltip content={saved ? 'Saved to your studio notes' : 'Save this study'}>
                    <IconButton
                      label="Save this study"
                      aria-pressed={saved}
                      onClick={() => setSaved(!saved)}
                    >
                      {saved ? (
                        <Check aria-hidden="true" size={20} />
                      ) : (
                        <Bookmark aria-hidden="true" size={20} />
                      )}
                    </IconButton>
                  </Tooltip>
                </div>
                <div className="control-row control-row--states">
                  <Button disabled>Not quite yet</Button>
                  <Button busy>Gathering…</Button>
                  <span className="specimen-label">Disabled & busy</span>
                </div>
                <div className="search-study">
                  <SearchInput
                    label="Find a little inspiration"
                    value={search}
                    onValueChange={setSearch}
                    placeholder="A texture, a title, a happy accident…"
                    hint="A search input study. Try typing, then Escape to clear."
                  />
                </div>
                <p className="demo-message" role="status">
                  {feedback ||
                    (saved
                      ? 'A good idea, kept for later.'
                      : search
                        ? `Your words: “${search}”`
                        : 'Try a button. Leave a little note. Make yourself at home.')}
                </p>
              </div>
              <div className="sticker-study">
                <Sticker tone="hot-pink" shape="round">
                  MADE
                  <br />
                  TO BE
                  <br />
                  REMADE.
                </Sticker>
                <Sticker tone="lime-pop" shape="tape">
                  a fresh start ↗
                </Sticker>
                <Annotation>
                  A little imperfect.
                  <br />A lot of possibility.
                </Annotation>
              </div>
            </div>
            <div className="category-study">
              <p className="specimen-label">The collection / 15 familiar categories</p>
              <div className="category-ribbon">
                {(Object.keys(CATEGORY_VISUALS) as CategorySlug[]).map((slug) => (
                  <CategoryLabel slug={slug} key={slug} />
                ))}
              </div>
              <p className="study-caption">
                A name comes with every color. The label always does the talking.
              </p>
            </div>
          </section>

          <section className="studio-section object-study" aria-label="Artistic object studies">
            <div className="study-topline">
              <SectionHeading
                number="04"
                eyebrow="Objects, not containers"
                title="The beginnings of a collection."
                description="A few original shapes for a future exhibition. Nothing behind glass."
              />
              <Annotation>Ideas you can almost touch.</Annotation>
            </div>
            <div className="object-assembly">
              <div className="object-assembly__books">
                <Bookshelf title="Fig. 02 — Stories worth keeping.">
                  <Book title="Small worlds" tone="comic-green" />
                  <Book title="Happy accidents" tone="lavender" number="02" />
                </Bookshelf>
              </div>
              <div className="object-assembly__vinyl">
                <VinylRecord title="Fig. 03 — Give it another spin." tone="cherry-red" />
              </div>
              <div className="object-assembly__pedestal">
                <Pedestal title="Fig. 04 — An idea taking shape.">
                  <LoopSculpture />
                </Pedestal>
              </div>
              <div className="object-assembly__material">
                <MaterialSample title="Fig. 05 — A useful little texture." />
                <Doodle kind="arrow" className="material-arrow" />
              </div>
            </div>
          </section>

          <section
            className="studio-section feedback-study"
            aria-label="Feedback and interaction studies"
          >
            <SectionHeading
              number="05"
              eyebrow="Even the in-between bits"
              title="A human touch, in every state."
            />
            <div className="feedback-assembly">
              <div className="loading-sheet">
                <p className="specimen-label">While we gather things</p>
                <Doodle kind="flower" />
                <LoadingIndicator />
                <Annotation>Good things take a moment.</Annotation>
              </div>
              <EmptyState
                action={{
                  label: 'Plant an idea',
                  onClick: () => setFeedback('One small idea. A very good beginning.'),
                }}
              />
              <ErrorState onRetry={() => setFeedback('A fresh start. You’ve got this.')} />
            </div>
            <div className="foundation-strip">
              <div>
                <p className="specimen-label">A little space to focus</p>
                <p>Two simple ways to take a closer look.</p>
              </div>
              <div className="control-row">
                <Button variant="secondary" onClick={() => setModalOpen(true)}>
                  Open a modal
                </Button>
                <Button variant="secondary" onClick={() => setDrawerOpen(true)}>
                  Peek in a drawer
                </Button>
              </div>
            </div>
            <div className="accessibility-note">
              <Sparkles aria-hidden="true" size={20} />
              <p>
                Made for curious hands, keyboard explorers and quieter motion. Focus stays visible.
                Labels stay clear. You set the pace.
              </p>
            </div>
          </section>
        </div>

        <div className="studio-footer">
          <Wordmark />
          <p>Old assets. New stories.</p>
          <span className="specimen-label">End of studies / keep making things.</span>
        </div>
      </div>
      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Every good thing starts somewhere."
        description="A modal study. A little room for one good idea."
      >
        <Sticker tone="lime-pop" shape="tape">
          Keep exploring.
        </Sticker>
        <p>
          This space is ready for future focused workflows. For now, it’s a place to pause and play.
        </p>
        <Button
          onClick={() => {
            setModalOpen(false);
            setFeedback('An idea to take with you.');
          }}
        >
          Take this idea <ArrowUpRight aria-hidden="true" size={18} />
        </Button>
      </Modal>
      <Drawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        title="The details have a story, too."
        description="A drawer study, for the things worth a closer look."
      >
        <MaterialSample title="An original material study" tone="lavender" texture="dots" />
        <p>Room for useful details, a few notes and a fresh perspective.</p>
        <Button variant="secondary" onClick={() => setDrawerOpen(false)}>
          Back to the studio
        </Button>
      </Drawer>
    </>
  );
}
