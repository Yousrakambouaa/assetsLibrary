import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import type { ExhibitArtifactKind } from './category-exhibits';
import { useExhibition3D } from './exhibition-3d';

type ModelKind = Extract<
  ExhibitArtifactKind,
  'collectible' | 'prefab' | 'material' | 'shader' | 'diorama' | 'mystery'
>;

const ThreeArtwork = lazy(() => import('./ThreeArtwork'));

export function WebGLArtwork({ kind, active }: { kind: ExhibitArtifactKind; active: boolean }) {
  const { enabled } = useExhibition3D();
  if (
    !enabled ||
    !['collectible', 'prefab', 'material', 'shader', 'diorama', 'mystery'].includes(kind)
  )
    return null;

  return (
    <Suspense fallback={null}>
      <VisibleThreeArtwork kind={kind as ModelKind} active={active} />
    </Suspense>
  );
}

function VisibleThreeArtwork({ kind, active }: { kind: ModelKind; active: boolean }) {
  const view = useRef<HTMLElement>(null);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    if (!view.current || !('IntersectionObserver' in window)) {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), {
      rootMargin: '80px',
    });
    observer.observe(view.current);
    return () => observer.disconnect();
  }, []);

  return <ThreeArtwork viewRef={view} kind={kind} active={active && visible} />;
}
