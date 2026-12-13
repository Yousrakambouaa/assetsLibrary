import { lazy, Suspense, useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Button } from '@/components/ui';
import { QueryView } from '@/components/ui/QueryView';
import type { Asset } from '@/types/api';
import { AudioPreview, FontPreview, ImagePreview } from './MediaPreviews';
import { SourcePreview } from './SourcePreview';
import { previewCapability, type Capability } from './preview-api';

const ModelPreview = lazy(() => import('./ModelPreview'));

function PreviewContent({
  asset,
  capability,
  fallback,
}: {
  asset: Asset;
  capability: Capability;
  fallback: ReactNode;
}) {
  const [modelOpen, setModelOpen] = useState(false);
  if (capability.status !== 'available' && capability.status !== 'limited') {
    return (
      <>
        {fallback}
        <p className="preview-message">{capability.message ?? 'Preview unavailable.'}</p>
      </>
    );
  }
  const body = (() => {
    switch (capability.kind) {
      case 'image':
        return (
          <ImagePreview
            id={asset.id}
            name={asset.name}
            width={capability.width}
            height={capability.height}
          />
        );
      case 'audio':
        return <AudioPreview id={asset.id} />;
      case 'font':
        return <FontPreview id={asset.id} />;
      case 'text':
      case 'unity':
        return (
          <SourcePreview
            source={capability.source ?? ''}
            truncated={!!capability.truncated}
            unity={capability.kind === 'unity'}
          />
        );
      case 'model':
        return (
          <>
            <Button
              variant="secondary"
              onClick={() => setModelOpen(!modelOpen)}
              aria-expanded={modelOpen}
            >
              {modelOpen ? 'Close model preview' : 'Load 3D model'}
            </Button>
            {modelOpen ? (
              <Suspense fallback={<p role="status">Opening model viewer…</p>}>
                <ModelPreview id={asset.id} extension={asset.extension.toLowerCase()} />
              </Suspense>
            ) : (
              fallback
            )}
          </>
        );
      default:
        return fallback;
    }
  })();
  return (
    <>
      {body}
      {capability.message && !capability.truncated && (
        <p className="preview-message">{capability.message}</p>
      )}
    </>
  );
}

export function AssetPreview({ asset, fallback }: { asset: Asset; fallback: ReactNode }) {
  const query = useQuery({
    queryKey: ['asset-preview', asset.id, asset.updated_at],
    queryFn: ({ signal }) => previewCapability(asset.id, signal),
    staleTime: 60_000,
    gcTime: 90_000,
  });
  return (
    <section className="asset-preview" aria-label="Asset preview">
      {(query.isPending || !query.data) && fallback}
      <QueryView query={query} label="Checking preview…">
        {(capability) => (
          <PreviewContent asset={asset} capability={capability} fallback={fallback} />
        )}
      </QueryView>
    </section>
  );
}
