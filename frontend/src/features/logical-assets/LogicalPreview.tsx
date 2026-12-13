import { useEffect, useId, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router';
import { env } from '@/app/env';
import { apiRequest } from '@/services/api/client';
import { previewUrl, readPreviewBytes } from '@/features/asset-preview/preview-api';
import type { Logical } from './logical-api';

type Manifest = {
  status: 'pending' | 'processing' | 'completed' | 'failed' | 'unsupported';
  kind?: 'image' | 'sprite' | 'animation' | 'geometry' | 'font' | 'audio' | 'summary';
  image?: string;
  asset_id?: string;
  duration?: number;
  loop?: boolean;
  pixelated?: boolean;
  message?: string;
  description?: string;
  frames?: { time: number; image: string }[];
  properties?: Record<string, string>;
  links?: { id: string; name: string }[];
};

function useVisibility() {
  const ref = useRef<HTMLDivElement>(null);
  const [visibility, setVisibility] = useState(() => {
    const visible = typeof IntersectionObserver === 'undefined';
    return { visible, seen: visible };
  });
  useEffect(() => {
    if (!ref.current || typeof IntersectionObserver === 'undefined') return;
    const observer = new IntersectionObserver(([entry]) =>
      setVisibility((previous) => ({
        visible: entry.isIntersecting,
        seen: previous.seen || entry.isIntersecting,
      })),
    );
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return { ref, ...visibility };
}

function useReducedMotion() {
  const [reduce, setReduce] = useState(
    () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false,
  );
  useEffect(() => {
    const preference = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    const update = () => setReduce(preference.matches);
    preference?.addEventListener('change', update);
    return () => preference?.removeEventListener('change', update);
  }, []);
  return reduce;
}

const EMPTY_FRAMES: NonNullable<Manifest['frames']> = [];

function SpriteMotion({ data, name, active }: { data: Manifest; name: string; active: boolean }) {
  const [frame, setFrame] = useState(0);
  const [hover, setHover] = useState(false);
  const [manual, setManual] = useState<boolean | null>(null);
  const [broken, setBroken] = useState(false);
  const reduce = useReducedMotion();
  const frames = data.frames ?? EMPTY_FRAMES;
  const playing = active && !broken && (manual ?? (hover && !reduce));
  useEffect(() => {
    if (!playing || !frames[frame] || !data.duration) return;
    const next = frame + 1;
    const end = frames[next]?.time ?? data.duration;
    const timer = window.setTimeout(
      () => {
        if (next < frames.length) setFrame(next);
        else if (data.loop) setFrame(0);
        else setManual(false);
      },
      Math.max(1, (end - frames[frame].time) * 1000),
    );
    return () => window.clearTimeout(timer);
  }, [data.duration, data.loop, frame, frames, playing]);

  if (broken) return <p role="status">Animation frames unavailable.</p>;
  return (
    <div
      className="logical-preview__motion"
      onPointerEnter={() => {
        setHover(true);
        setManual(null);
      }}
      onPointerLeave={() => setHover(false)}
    >
      <img
        src={env.apiBaseUrl + (frames[frame]?.image ?? data.image)}
        alt={name}
        data-pixelated="true"
        onError={() => setBroken(true)}
      />
      {playing &&
        frames.map((item) => (
          <img
            key={item.time}
            src={env.apiBaseUrl + item.image}
            alt=""
            aria-hidden="true"
            className="logical-preview__preload"
          />
        ))}
      <button
        type="button"
        className="logical-preview__control"
        onClick={() => {
          if (!playing && frame === frames.length - 1) setFrame(0);
          setManual(!playing);
        }}
      >
        {playing ? 'Pause' : 'Play'} animation
      </button>
    </div>
  );
}

function CardFont({ id }: { id: string }) {
  const unique = useId();
  const family = 'ArcaCard' + unique.replace(/[^a-z0-9]/gi, '');
  const [state, setState] = useState('loading');
  useEffect(() => {
    const controller = new AbortController();
    let face: FontFace | undefined;
    void readPreviewBytes(id, 8 * 1024 * 1024, controller.signal)
      .then(async (data) => {
        if (controller.signal.aborted) return;
        face = await new FontFace(family, data).load();
        if (!controller.signal.aborted) {
          document.fonts.add(face);
          setState('ready');
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setState('failed');
      });
    return () => {
      controller.abort();
      if (face) document.fonts.delete(face);
    };
  }, [family, id]);
  if (state !== 'ready')
    return <p>{state === 'loading' ? 'Loading font…' : 'Font sample unavailable'}</p>;
  return (
    <p className="logical-preview__font" style={{ fontFamily: family }} aria-label="Font sample">
      Aa 123
    </p>
  );
}

let currentAudio: HTMLAudioElement | null = null;

function CardAudio({ id, duration, name }: { id: string; duration?: number; name: string }) {
  const audio = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const player = audio.current;
    return () => {
      player?.pause();
      if (currentAudio === player) currentAudio = null;
    };
  }, []);
  return (
    <div className="logical-preview__audio">
      <audio
        ref={audio}
        src={previewUrl(id, 'content')}
        preload="none"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onError={() => setFailed(true)}
      />
      <button
        type="button"
        className="logical-preview__control"
        disabled={failed}
        aria-label={(playing ? 'Pause ' : 'Play ') + name}
        onClick={() => {
          const player = audio.current;
          if (!player) return;
          if (!player.paused) {
            player.pause();
            return;
          }
          if (currentAudio !== player) currentAudio?.pause();
          currentAudio = player;
          void player.play().catch((error: unknown) => {
            if (!(error instanceof DOMException && error.name === 'AbortError')) setFailed(true);
          });
        }}
      >
        {playing ? 'Pause audio' : 'Play audio'}
      </button>
      {failed ? (
        <span role="status">Playback unavailable</span>
      ) : (
        duration != null && <span>{duration.toFixed(1)} s</span>
      )}
    </div>
  );
}

function Still({ src, name, pixelated }: { src: string; name: string; pixelated?: boolean }) {
  const [failed, setFailed] = useState(false);
  if (failed) return <p role="status">Image unavailable</p>;
  return (
    <img
      src={src}
      alt={name}
      loading="lazy"
      decoding="async"
      data-pixelated={pixelated}
      onError={() => setFailed(true)}
    />
  );
}

export function LogicalPreview({ item, detail = false }: { item: Logical; detail?: boolean }) {
  const { ref, visible, seen } = useVisibility();
  const query = useQuery({
    queryKey: ['logical-preview', item.id],
    queryFn: ({ signal }) =>
      apiRequest<Manifest>('/logical-assets/' + encodeURIComponent(item.id) + '/preview', {
        signal,
      }),
    enabled: visible || seen,
    refetchInterval: (query) =>
      visible &&
      (!query.state.data || ['pending', 'processing'].includes(query.state.data.status)) &&
      !query.state.error
        ? 650
        : false,
    staleTime: 20_000,
    retry: false,
  });
  const data = query.data;
  return (
    <div
      ref={ref}
      className="curated-card__art"
      data-preview={data?.kind ?? 'status'}
      data-detail={detail}
    >
      {query.isError ? (
        <p>Preview unavailable</p>
      ) : !data ? (
        <p>Loading preview…</p>
      ) : data.status === 'pending' || data.status === 'processing' ? (
        <p>Preparing preview…</p>
      ) : data.status !== 'completed' ? (
        <p title={data.message}>
          {data.status === 'unsupported' ? 'Preview unavailable' : 'Preview failed'}
        </p>
      ) : data.kind === 'animation' ? (
        <SpriteMotion key={data.image} data={data} name={item.name} active={visible} />
      ) : data.kind === 'font' && data.asset_id ? (
        <CardFont key={data.asset_id} id={data.asset_id} />
      ) : data.kind === 'audio' && data.asset_id ? (
        <CardAudio
          key={data.asset_id}
          id={data.asset_id}
          duration={data.duration}
          name={item.name}
        />
      ) : data.kind === 'summary' ? (
        <div className="logical-preview__summary">
          <p>{data.description}</p>
          <dl>
            {Object.entries(data.properties ?? {}).map(([key, value]) => (
              <div key={key}>
                <dt>{key}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          {detail &&
            data.links?.map((link) => (
              <Link key={link.id} to={'/assets/' + encodeURIComponent(link.id)}>
                {link.name}
              </Link>
            ))}
        </div>
      ) : (
        <>
          <Still
            key={data.image ?? data.asset_id}
            src={
              data.image
                ? env.apiBaseUrl + data.image
                : previewUrl(data.asset_id ?? item.entry.id, 'thumbnail')
            }
            name={item.name}
            pixelated={data.pixelated || item.kind === 'sprite'}
          />
          {data.kind === 'geometry' && (
            <span className="logical-preview__badge">Geometry only</span>
          )}
        </>
      )}
    </div>
  );
}
