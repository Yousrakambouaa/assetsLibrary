import { useEffect, useRef, useState } from 'react';
import {
  AmbientLight,
  Box3,
  DirectionalLight,
  GridHelper,
  LoadingManager,
  Mesh,
  MeshStandardMaterial,
  Object3D,
  PerspectiveCamera,
  Scene,
  Texture,
  Vector3,
  WebGLRenderer,
  DoubleSide,
  type Material,
  type BufferGeometry,
} from 'three';
import { FBXLoader } from 'three/addons/loaders/FBXLoader.js';
import { OBJLoader } from 'three/addons/loaders/OBJLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { Button } from '@/components/ui';
import { readPreviewBytes } from './preview-api';

const blankImage = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7';

function disposeMaterials(materials: Set<Material>) {
  const textures = new Set<Texture>();
  for (const material of materials) {
    for (const value of Object.values(material)) if (value instanceof Texture) textures.add(value);
    material.dispose();
  }
  for (const texture of textures) texture.dispose();
}

function parseModel(bytes: ArrayBuffer, extension: string) {
  if (extension === '.obj')
    return new OBJLoader().parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
  const manager = new LoadingManager();
  // Every FBX texture URL (including an embedded image) resolves to a fixed local pixel.
  manager.setURLModifier(() => blankImage);
  const blobs: string[] = [];
  const createUrl = URL.createObjectURL;
  try {
    URL.createObjectURL = (object) => {
      const url = createUrl.call(URL, object);
      blobs.push(url);
      return url;
    };
    return new FBXLoader(manager).parse(bytes, '');
  } finally {
    URL.createObjectURL = createUrl;
    for (const url of blobs) URL.revokeObjectURL(url);
  }
}

type ViewerActions = {
  reset: () => void;
  grid: (show: boolean) => void;
  wire: (show: boolean) => void;
};

export default function ModelPreview({ id, extension }: { id: string; extension: string }) {
  const host = useRef<HTMLDivElement>(null);
  const actions = useRef<ViewerActions | null>(null);
  const [status, setStatus] = useState('Loading model…');
  const [ready, setReady] = useState(false);
  const [gridVisible, setGridVisible] = useState(true);
  const [wire, setWire] = useState(false);

  useEffect(() => {
    const element = host.current;
    if (!element) return;
    const controller = new AbortController();
    const geometries = new Set<BufferGeometry>();
    const materials = new Set<Material>();
    let renderer: WebGLRenderer | undefined;
    let controls: OrbitControls | undefined;
    let resize: ResizeObserver | undefined;
    let observer: IntersectionObserver | undefined;
    let visible = true;
    let frame = 0;
    let invalidate = () => {};
    let restoreContext = () => {};
    const onVisibility = () => invalidate();

    function release() {
      if (frame) cancelAnimationFrame(frame);
      resize?.disconnect();
      observer?.disconnect();
      document.removeEventListener('visibilitychange', onVisibility);
      controls?.dispose();
      for (const geometry of geometries) geometry.dispose();
      disposeMaterials(materials);
      if (renderer) {
        renderer.domElement.removeEventListener('webglcontextlost', restoreContext);
        renderer.dispose();
        renderer.forceContextLoss();
        renderer.domElement.remove();
      }
      actions.current = null;
    }

    void readPreviewBytes(id, 8 * 1024 * 1024, controller.signal)
      .then((bytes) => {
        if (controller.signal.aborted) return;
        const model = parseModel(bytes, extension);
        const originals = new Set<Material>();
        const neutral = new MeshStandardMaterial({
          color: '#acc1df',
          roughness: 0.82,
          side: DoubleSide,
        });
        materials.add(neutral);
        const scene = new Scene();
        let vertices = 0;
        let meshes = 0;
        model.traverse((object) => {
          if (!(object instanceof Mesh)) return;
          geometries.add(object.geometry);
          for (const material of Array.isArray(object.material)
            ? object.material
            : [object.material])
            originals.add(material);
          const positions = object.geometry.getAttribute('position');
          vertices += positions?.count ?? 0;
          if (positions?.count >= 3) meshes++;
          object.material = neutral;
        });
        disposeMaterials(originals);
        if (!meshes || vertices > 1_500_000)
          throw new Error('Model has no supported mesh or exceeds the geometry limit.');
        model.updateMatrixWorld(true);
        const box = new Box3().setFromObject(model);
        const size = box.getSize(new Vector3());
        const center = box.getCenter(new Vector3());
        const span = Math.max(size.x, size.y, size.z);
        if (
          box.isEmpty() ||
          !Number.isFinite(span) ||
          span <= 0 ||
          ![center.x, center.y, center.z].every(Number.isFinite)
        ) {
          throw new Error('Model bounds could not be framed.');
        }
        const normalized = new Object3D();
        model.position.sub(center);
        normalized.add(model);
        normalized.scale.setScalar(2.5 / span);
        scene.add(normalized);
        scene.add(new AmbientLight('#ffffff', 2));
        const light = new DirectionalLight('#ffffff', 2.4);
        light.position.set(4, 7, 5);
        scene.add(light);
        const floor = new GridHelper(8, 16, '#6c6680', '#b8b3c8');
        floor.position.y = (-size.y / span) * 1.25;
        scene.add(floor);
        geometries.add(floor.geometry);
        for (const material of Array.isArray(floor.material) ? floor.material : [floor.material])
          materials.add(material);
        const camera = new PerspectiveCamera(42, 1, 0.01, 150);
        renderer = new WebGLRenderer({ antialias: true, alpha: true });
        renderer.setPixelRatio(Math.min(1.5, window.devicePixelRatio || 1));
        element.append(renderer.domElement);
        renderer.domElement.setAttribute('aria-label', 'Interactive model viewport');
        renderer.domElement.tabIndex = 0;
        controls = new OrbitControls(camera, renderer.domElement);
        controls.listenToKeyEvents(renderer.domElement);
        controls.minDistance = 0.2;
        controls.maxDistance = 30;
        invalidate = () => {
          if (!visible || document.hidden || frame) return;
          frame = requestAnimationFrame(() => {
            frame = 0;
            if (visible && !document.hidden) renderer?.render(scene, camera);
          });
        };
        controls.addEventListener('change', invalidate);
        const reset = () => {
          const distance = 6 / Math.min(1, camera.aspect);
          camera.position.set(distance * 0.65, distance * 0.45, distance * 0.75);
          controls?.target.set(0, 0, 0);
          controls?.update();
          invalidate();
        };
        const measure = () => {
          const w = Math.max(1, element.clientWidth);
          const h = Math.max(1, element.clientHeight);
          camera.aspect = w / h;
          camera.updateProjectionMatrix();
          renderer?.setSize(w, h, false);
          invalidate();
        };
        if (typeof ResizeObserver !== 'undefined') {
          resize = new ResizeObserver(measure);
          resize.observe(element);
        }
        if (typeof IntersectionObserver !== 'undefined') {
          observer = new IntersectionObserver(([entry]) => {
            visible = entry.isIntersecting;
            invalidate();
          });
          observer.observe(element);
        }
        document.addEventListener('visibilitychange', onVisibility);
        restoreContext = () => {
          setReady(false);
          setStatus('WebGL context was lost. Reopen the preview to try again.');
        };
        renderer.domElement.addEventListener('webglcontextlost', restoreContext);
        measure();
        reset();
        actions.current = {
          reset,
          grid: (show) => {
            floor.visible = show;
            invalidate();
          },
          wire: (show) => {
            neutral.wireframe = show;
            invalidate();
          },
        };
        setStatus('');
        setReady(true);
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        release();
        setReady(false);
        setStatus('The model could not be parsed or WebGL is unavailable.');
      });

    return () => {
      controller.abort();
      release();
    };
  }, [id, extension]);

  return (
    <div>
      <div className="preview-controls">
        <Button variant="secondary" disabled={!ready} onClick={() => actions.current?.reset()}>
          Reset camera
        </Button>
        <Button
          variant="secondary"
          disabled={!ready}
          aria-pressed={gridVisible}
          onClick={() => {
            actions.current?.grid(!gridVisible);
            setGridVisible(!gridVisible);
          }}
        >
          Grid
        </Button>
        <Button
          variant="secondary"
          disabled={!ready}
          aria-pressed={wire}
          onClick={() => {
            actions.current?.wire(!wire);
            setWire(!wire);
          }}
        >
          Wireframe
        </Button>
      </div>
      <div ref={host} className="preview-model" hidden={!ready && !status.startsWith('Loading')} />
      {status ? (
        <p role="status">{status}</p>
      ) : (
        <p className="inspection-note">
          Drag to orbit, right-drag or use arrow keys to pan, and scroll to zoom.
        </p>
      )}
    </div>
  );
}
