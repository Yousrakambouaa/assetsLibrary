import { Canvas, useThree } from '@react-three/fiber';
import { View } from '@react-three/drei';
import { useEffect } from 'react';
import { createPortal } from 'react-dom';

function InvalidateOnViewportChange() {
  const invalidate = useThree((state) => state.invalidate);

  useEffect(() => {
    const redraw = () => invalidate();
    window.addEventListener('scroll', redraw, { passive: true });
    window.addEventListener('resize', redraw, { passive: true });
    return () => {
      window.removeEventListener('scroll', redraw);
      window.removeEventListener('resize', redraw);
    };
  }, [invalidate]);

  return null;
}

function CanvasLifecycle({ onReady }: { onReady: (ready: boolean) => void }) {
  const gl = useThree((state) => state.gl);

  useEffect(() => {
    const lost = (event: Event) => {
      event.preventDefault();
      onReady(false);
    };
    const restored = () => onReady(true);
    gl.domElement.addEventListener('webglcontextlost', lost);
    gl.domElement.addEventListener('webglcontextrestored', restored);
    onReady(true);
    return () => {
      gl.domElement.removeEventListener('webglcontextlost', lost);
      gl.domElement.removeEventListener('webglcontextrestored', restored);
    };
  }, [gl, onReady]);

  return null;
}

export function ExhibitionCanvas({ onReady }: { onReady: (ready: boolean) => void }) {
  return createPortal(
    <div className="exhibition-webgl" aria-hidden="true" data-exhibition-webgl>
      <Canvas
        frameloop="demand"
        dpr={[1, 1.35]}
        camera={{ position: [0, 0, 6], fov: 35, near: 0.1, far: 40 }}
        gl={{ alpha: true, antialias: true, powerPreference: 'low-power' }}
        fallback={null}
        onCreated={({ gl }) => gl.setClearColor('#000000', 0)}
      >
        <CanvasLifecycle onReady={onReady} />
        <InvalidateOnViewportChange />
        <View.Port />
      </Canvas>
    </div>,
    document.body,
  );
}
