import { Pause, Play, Scan } from 'lucide-react';
import { useEffect, useId, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router';
import { env } from '@/app/env';
import { apiRequest } from '@/services/api/client';
import { previewUrl, readPreviewBytes } from '@/features/asset-preview/preview-api';
import { fetchLogicalPreview, type Logical, type Manifest } from './logical-api';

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

function motionFrameUrl(path: string | undefined, poster: boolean) {
  const reviewed = path?.match(
    /^\/logical-preview-artifacts\/617dbc8e9aa536e6ebe1912b8b479d40b7dba9bdbfbcc42e7949ef44c27bc6d6\/([0-4])\.png$/,
  );
  if (reviewed)
    return (
      import.meta.env.BASE_URL +
      'reviewed-previews/loft-death-vfx/' +
      (poster ? '3' : reviewed[1]) +
      '.png'
    );
  return env.apiBaseUrl + path;
}

function SpriteMotion({
  data,
  name,
  active,
  controls,
}: {
  data: Manifest;
  name: string;
  active: boolean;
  controls: boolean;
}) {
  const stage = useRef<HTMLDivElement>(null);
  const [speed, setSpeed] = useState(1);
  const [loop, setLoop] = useState(Boolean(data.loop));
  const [dark, setDark] = useState(false);
  const [frame, setFrame] = useState(0);
  const [hover, setHover] = useState(false);
  const [manual, setManual] = useState<boolean | null>(null);
  const [broken, setBroken] = useState(false);
  const reduce = useReducedMotion();
  const frames = data.frames ?? EMPTY_FRAMES;
  const playing = active && !broken && (manual ?? (!controls && hover && !reduce));
  useEffect(() => {
    if (!playing || !frames[frame] || !data.duration) return;
    const next = frame + 1;
    const end = frames[next]?.time ?? data.duration;
    const timer = window.setTimeout(
      () => {
        if (next < frames.length) setFrame(next);
        else if (loop) setFrame(0);
        else setManual(false);
      },
      Math.max(1, ((end - frames[frame].time) * 1000) / speed),
    );
    return () => window.clearTimeout(timer);
  }, [data.duration, loop, frame, frames, playing, speed]);

  if (broken) return <p role="status">Animation frames unavailable.</p>;
  return (
    <div
      className="logical-preview__motion"
      ref={stage}
      data-vfx-background={controls && dark ? 'dark' : undefined}
      onPointerEnter={() => {
        if (controls) return;
        setHover(true);
        setManual(null);
      }}
      onPointerLeave={() => setHover(false)}
    >
      <img
        src={motionFrameUrl(
          (playing || frame > 0 || manual === false ? frames[frame]?.image : data.image) ??
            data.image,
          !playing && frame === 0 && manual !== false,
        )}
        alt={name}
        data-pixelated={data.pixelated}
        onError={() => setBroken(true)}
      />
      {playing &&
        frames
          .slice(frame + 1, frame + 9)
          .map((item) => (
            <img
              key={item.time}
              src={motionFrameUrl(item.image, false)}
              alt=""
              aria-hidden="true"
              className="logical-preview__preload"
            />
          ))}
      <button
        type="button"
        className="logical-preview__control logical-preview__play"
        aria-label={playing ? 'Pause animation' : 'Play animation'}
        onClick={() => {
          if (!playing && frame === frames.length - 1) setFrame(0);
          setManual(!playing);
        }}
      >
        {playing ? <Pause size={18} aria-hidden="true" /> : <Play size={18} aria-hidden="true" />}
      </button>
      {controls && (
        <div className="logical-preview__timeline">
          <button
            type="button"
            onClick={() => {
              setFrame(0);
              setManual(true);
            }}
          >
            Replay
          </button>
          <label>
            Timeline
            <input
              type="range"
              min={0}
              max={Math.max(0, frames.length - 1)}
              value={frame}
              aria-valuetext={`${(frames[frame]?.time ?? 0).toFixed(2)} seconds`}
              onChange={(event) => {
                setManual(false);
                setFrame(Number(event.target.value));
              }}
            />
          </label>
          <label>
            Speed
            <select value={speed} onChange={(event) => setSpeed(Number(event.target.value))}>
              <option value={0.5}>0.5?</option>
              <option value={1}>1?</option>
              <option value={2}>2?</option>
            </select>
          </label>
          <label>
            <input
              type="checkbox"
              checked={loop}
              onChange={(event) => setLoop(event.target.checked)}
            />{' '}
            Loop
          </label>
          <button type="button" aria-pressed={dark} onClick={() => setDark(!dark)}>
            Dark background
          </button>
          <button
            type="button"
            onClick={() => {
              if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
              else void stage.current?.requestFullscreen?.().catch(() => {});
            }}
          >
            Fullscreen
          </button>
        </div>
      )}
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
  const [waveform, setWaveform] = useState<number[]>([]);
  const [requestedWaveform, setRequestedWaveform] = useState(false);
  useEffect(() => {
    if (!requestedWaveform || !duration || duration > 25 || typeof AudioContext === 'undefined')
      return;
    const controller = new AbortController();
    const context = new AudioContext();
    void readPreviewBytes(id, 2 * 1024 * 1024, controller.signal)
      .then((data) => context.decodeAudioData(data))
      .then((decoded) => {
        if (controller.signal.aborted || decoded.duration > 25) return;
        const samples = decoded.getChannelData(0);
        const buckets = Array.from({ length: 32 }, (_, bucket) => {
          let peak = 0;
          const end = Math.floor(((bucket + 1) * samples.length) / 32);
          for (let i = Math.floor((bucket * samples.length) / 32); i < end; i += 1)
            peak = Math.max(peak, Math.abs(samples[i]));
          return peak;
        });
        setWaveform(buckets);
      })
      .catch(() => {})
      .finally(() => {
        if (context.state !== 'closed') void context.close().catch(() => {});
      });
    return () => controller.abort();
  }, [duration, id, requestedWaveform]);
  return (
    <div className="logical-preview__audio">
      {waveform.length > 0 && (
        <div className="logical-preview__waveform" role="img" aria-label="Audio waveform">
          {waveform.map((amplitude, index) => (
            <i key={index} style={{ height: Math.max(3, amplitude * 100) + '%' }} />
          ))}
        </div>
      )}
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
          setRequestedWaveform(true);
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
  const client = useQueryClient();
  const queryKey = ['logical-preview', item.id];
  const query = useQuery({
    queryKey,
    queryFn: ({ signal }) => fetchLogicalPreview(item.id, signal),
    enabled: visible || seen,
    refetchInterval: (query) =>
      visible &&
      query.state.dataUpdateCount < 8 &&
      (!query.state.data ||
        ['pending', 'processing'].includes(
          query.state.data.unity?.status ?? query.state.data.status,
        )) &&
      !query.state.error
        ? query.state.data?.provider === 'unity' || query.state.data?.unity
          ? Math.min(30000, 1400 * 2 ** query.state.dataUpdateCount)
          : 850
        : false,
    staleTime: 60_000,
    refetchOnWindowFocus: false,
    retry: false,
  });
  const data = query.data;
  const busy = !data || data.status === 'pending' || data.status === 'processing';
  const deferred =
    busy && !query.isFetching && (client.getQueryState(queryKey)?.dataUpdateCount ?? 0) >= 8;
  const fallback = query.isError || busy || data?.status !== 'completed';
  const [checkerboard, setCheckerboard] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [retryError, setRetryError] = useState(false);
  const retryAvailable =
    (data?.unity?.status ?? (data?.provider === 'unity' && data.status)) === 'failed';
  return (
    <div
      ref={ref}
      className="curated-card__art"
      data-preview={data?.kind ?? 'status'}
      data-provider={data?.provider}
      data-detail={detail}
      data-checkerboard={checkerboard}
    >
      {fallback ? (
        <div className="logical-preview__fallback">
          <Scan className="logical-preview__fallback-mark" size={21} aria-hidden="true" />
          <span>{item.kind.replaceAll('_', ' ')}</span>
          <p>
            {query.isError || data?.status === 'failed'
              ? 'Preview unavailable'
              : data?.status === 'unsupported'
                ? 'No visual preview'
                : deferred || data?.provider === 'unity'
                  ? 'Queued for preview'
                  : 'Preview pending'}
          </p>
          {detail && data?.message && <small>{data.message}</small>}
          {detail && deferred && (
            <button
              type="button"
              className="logical-preview__control"
              onClick={() => void query.refetch()}
            >
              Check preview
            </button>
          )}
        </div>
      ) : data.kind === 'animation' ? (
        <SpriteMotion
          key={data.image}
          data={data}
          name={item.name}
          active={visible}
          controls={detail && item.kind === 'vfx'}
        />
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
          {(data.kind === 'geometry' || data.completeness === 'geometry') &&
            (!detail || data.provider !== 'unity') && (
              <span className="logical-preview__badge">Geometry only</span>
            )}
        </>
      )}
      {detail &&
        data?.status === 'completed' &&
        ['image', 'sprite', 'animation'].includes(data.kind ?? '') && (
          <button
            type="button"
            className="logical-preview__control logical-preview__checkerboard"
            aria-pressed={checkerboard}
            onClick={() => setCheckerboard(!checkerboard)}
          >
            Transparency grid
          </button>
        )}
      {detail && retryAvailable && (
        <button
          type="button"
          className="logical-preview__control"
          disabled={retrying}
          onClick={() => {
            setRetrying(true);
            setRetryError(false);
            void apiRequest('/logical-assets/' + encodeURIComponent(item.id) + '/preview', {
              method: 'POST',
            })
              .then(() => query.refetch())
              .catch(() => setRetryError(true))
              .finally(() => setRetrying(false));
          }}
        >
          {retryError ? 'Try again' : 'Retry Unity preview'}
        </button>
      )}
      {detail && data?.provider === 'unity' && data.status === 'completed' && (
        <span className="logical-preview__badge">
          {data.kind === 'animation'
            ? data.completeness === 'partial-motion'
              ? 'Partial particle capture'
              : 'Unity motion preview'
            : data.completeness === 'geometry'
              ? 'Unity geometry preview'
              : 'Unity static preview'}
        </span>
      )}
    </div>
  );
}
