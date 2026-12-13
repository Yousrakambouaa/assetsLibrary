import { useEffect, useId, useState } from 'react';
import { Button } from '@/components/ui';
import { previewUrl, readPreviewBytes } from './preview-api';

export function ImagePreview({
  id,
  name,
  width,
  height,
}: {
  id: string;
  name: string;
  width?: number;
  height?: number;
}) {
  const [zoom, setZoom] = useState(0);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [dimensions, setDimensions] = useState({ width, height });
  const [attempt, setAttempt] = useState(0);
  return (
    <div>
      <div className="preview-controls" aria-label="Image controls">
        <Button variant="secondary" disabled={status !== 'ready'} onClick={() => setZoom(0)}>
          Fit
        </Button>
        <Button variant="secondary" disabled={status !== 'ready'} onClick={() => setZoom(1)}>
          Original size
        </Button>
        <Button
          variant="secondary"
          disabled={status !== 'ready'}
          onClick={() => setZoom(Math.max(0.25, (zoom || 1) / 1.5))}
        >
          Zoom out
        </Button>
        <Button
          variant="secondary"
          disabled={status !== 'ready'}
          onClick={() => setZoom(Math.min(4, (zoom || 1) * 1.5))}
        >
          Zoom in
        </Button>
        {dimensions.width && dimensions.height && (
          <span>
            {dimensions.width} × {dimensions.height} px
          </span>
        )}
      </div>
      <div className="preview-image" tabIndex={0} aria-label="Image viewport">
        {status !== 'error' && (
          <img
            key={attempt}
            src={previewUrl(id, 'content')}
            alt={name}
            decoding="async"
            style={
              zoom && dimensions.width
                ? { width: dimensions.width * zoom, maxWidth: 'none', maxHeight: 'none' }
                : undefined
            }
            onLoad={(event) => {
              const image = event.currentTarget;
              setDimensions({ width: image.naturalWidth, height: image.naturalHeight });
              setStatus('ready');
            }}
            onError={() => setStatus('error')}
          />
        )}
        {status === 'loading' && <p role="status">Decoding image…</p>}
        {status === 'error' && <p role="alert">The browser could not decode this image.</p>}
      </div>
      {status === 'error' && (
        <Button
          variant="secondary"
          onClick={() => {
            setAttempt(attempt + 1);
            setStatus('loading');
          }}
        >
          Retry image
        </Button>
      )}
    </div>
  );
}

export function AudioPreview({ id }: { id: string }) {
  const [status, setStatus] = useState('');
  const [attempt, setAttempt] = useState(0);
  return (
    <div className="preview-audio">
      <audio
        key={attempt}
        aria-label="Audio preview"
        controls
        preload="metadata"
        src={previewUrl(id, 'content')}
        onLoadStart={() => setStatus('Loading audio metadata…')}
        onWaiting={() => setStatus('Buffering audio…')}
        onLoadedMetadata={() => setStatus('')}
        onCanPlay={() => setStatus('')}
        onError={() => setStatus('The browser could not play this audio or codec.')}
      />
      {status && <p role="status">{status}</p>}
      {status.startsWith('The browser') && (
        <Button variant="secondary" onClick={() => setAttempt(attempt + 1)}>
          Retry audio
        </Button>
      )}
    </div>
  );
}

export function FontPreview({ id }: { id: string }) {
  const reactId = useId();
  const family = 'ArcaPreview' + reactId.replace(/[^a-zA-Z0-9]/g, '');
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [sample, setSample] = useState('The quick brown fox jumps over the lazy dog.');
  const [size, setSize] = useState(40);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let face: FontFace | undefined;
    void readPreviewBytes(id, 8 * 1024 * 1024, controller.signal)
      .then(async (bytes) => {
        if (controller.signal.aborted) return;
        face = new FontFace(family, bytes);
        await face.load();
        if (controller.signal.aborted) return;
        document.fonts.add(face);
        setStatus('ready');
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus('error');
      });
    return () => {
      controller.abort();
      if (face) document.fonts.delete(face);
    };
  }, [id, family, attempt]);

  if (status === 'loading') return <p role="status">Loading font…</p>;
  if (status === 'error')
    return (
      <div role="alert">
        <p>The font could not be loaded.</p>
        <Button
          variant="secondary"
          onClick={() => {
            setStatus('loading');
            setAttempt(attempt + 1);
          }}
        >
          Retry font
        </Button>
      </div>
    );
  return (
    <div className="preview-font">
      <label>
        Sample text
        <textarea
          value={sample}
          maxLength={400}
          onChange={(event) => setSample(event.target.value)}
        />
      </label>
      <label>
        Font size · {size}px
        <input
          type="range"
          min="14"
          max="96"
          value={size}
          onChange={(event) => setSize(Number(event.target.value))}
        />
      </label>
      <p style={{ fontFamily: family, fontSize: size }}>{sample}</p>
    </div>
  );
}
