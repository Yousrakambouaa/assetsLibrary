import { useEffect, useRef, useState } from 'react';
import {
  HemisphereLight,
  ACESFilmicToneMapping,
  PCFSoftShadowMap,
  PMREMGenerator,
  PlaneGeometry,
  ShadowMaterial,
  type WebGLRenderTarget,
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
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { Button } from '@/components/ui';
import { readPreviewBytes } from './preview-api';
import { appearanceOptions, studioMaterial } from './reviewedAppearances';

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
  zoom: (factor: number) => void;
  glb: () => Promise<ArrayBuffer>;
};

export default function ModelPreview({
  id,
  extension,
  compact = false,
  initialAppearance = -1,
}: {
  id: string;
  extension: string;
  compact?: boolean;
  initialAppearance?: number;
}) {
  const host = useRef<HTMLDivElement>(null);
  const actions = useRef<ViewerActions | null>(null);
  const [status, setStatus] = useState('Loading model…');
  const [ready, setReady] = useState(false);
  const [gridVisible, setGridVisible] = useState(false);
  const [backdrop, setBackdrop] = useState('mist');
  const appearances = appearanceOptions(id);
  const lowFill = appearances[0]?.studioProfile === 'low-fill';
  const [appearance, setAppearance] = useState(lowFill ? 0 : initialAppearance);
  const [artifactStatus, setArtifactStatus] = useState('');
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
    let environment: WebGLRenderTarget | undefined;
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
      environment?.dispose();
      if (renderer) {
        renderer.domElement.removeEventListener('webglcontextlost', restoreContext);
        renderer.dispose();
        renderer.forceContextLoss();
        renderer.domElement.remove();
      }
      actions.current = null;
    }

    void readPreviewBytes(id, 8 * 1024 * 1024, controller.signal)
      .then(async (bytes) => {
        if (controller.signal.aborted) return;
        const originals = new Set<Material>();
        const alternate = await studioMaterial(id, appearance, bytes, controller.signal);
        if (alternate) materials.add(alternate);
        if (controller.signal.aborted) {
          disposeMaterials(materials);
          return;
        }
        const neutral = new MeshStandardMaterial({
          color: '#697a92',
          roughness: 0.82,
          side: DoubleSide,
        });
        materials.add(neutral);
        const model = parseModel(bytes, extension);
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
          if (alternate && Array.isArray(object.material) && object.material.length > 1)
            throw new Error('The reviewed appearance cannot be applied to multiple source slots.');
          object.material = alternate ?? neutral;
          object.castShadow = true;
          object.receiveShadow = true;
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
        scene.add(new HemisphereLight('#f3f8ff', '#c3adc1', lowFill ? 0.65 : 1.1));
        const light = new DirectionalLight('#fff1dd', lowFill ? 2.1 : 2.9);
        light.position.set(4, 7, 5);
        light.castShadow = true;
        light.shadow.mapSize.set(1024, 1024);
        light.shadow.camera.left = light.shadow.camera.bottom = -3;
        light.shadow.camera.right = light.shadow.camera.top = 3;
        light.shadow.normalBias = 0.025;
        light.shadow.radius = 4;
        scene.add(light);
        const fill = new DirectionalLight('#b9dfff', lowFill ? 0.7 : 1.5);
        fill.position.set(-4, 3, -5);
        scene.add(fill);
        const ground = new Mesh(new PlaneGeometry(50, 50), new ShadowMaterial({ opacity: 0.25 }));
        ground.rotation.x = -Math.PI / 2;
        ground.position.y = (-size.y / span) * 1.25 - 0.015;
        ground.receiveShadow = true;
        geometries.add(ground.geometry);
        materials.add(ground.material);
        scene.add(ground);
        const floor = new GridHelper(8, 16, '#6c6680', '#b8b3c8');
        floor.position.y = (-size.y / span) * 1.25;
        floor.visible = false;
        scene.add(floor);
        geometries.add(floor.geometry);
        for (const material of Array.isArray(floor.material) ? floor.material : [floor.material])
          materials.add(material);
        const camera = new PerspectiveCamera(42, 1, 0.01, 150);
        renderer = new WebGLRenderer({
          antialias: true,
          alpha: true,
          preserveDrawingBuffer: lowFill && !compact,
        });
        renderer.shadowMap.enabled = true;
        renderer.shadowMap.type = PCFSoftShadowMap;
        renderer.toneMapping = ACESFilmicToneMapping;
        const generator = new PMREMGenerator(renderer);
        const room = new RoomEnvironment();
        try {
          environment = generator.fromScene(room, 0.04);
          scene.environment = environment.texture;
          scene.environmentIntensity = lowFill ? 0.3 : 0.55;
        } finally {
          room.dispose();
          generator.dispose();
        }
        renderer.setPixelRatio(Math.min(1.5, window.devicePixelRatio || 1));
        element.append(renderer.domElement);
        renderer.domElement.setAttribute('aria-label', 'Interactive model viewport');
        renderer.domElement.tabIndex = compact ? -1 : 0;
        controls = new OrbitControls(camera, renderer.domElement);
        if (!compact) controls.listenToKeyEvents(renderer.domElement);
        controls.autoRotate = compact;
        controls.autoRotateSpeed = 0.75;
        controls.enableDamping = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        controls.minDistance = 0.2;
        controls.maxDistance = 30;
        invalidate = () => {
          if (!visible || document.hidden || frame) return;
          frame = requestAnimationFrame(() => {
            frame = 0;
            if (!visible || document.hidden) return;
            controls?.update();
            renderer?.render(scene, camera);
            if (compact) invalidate();
          });
        };
        controls.addEventListener('change', invalidate);
        const reset = () => {
          const radius = size.length() * (1.25 / span);
          const verticalFov = (camera.fov * Math.PI) / 360;
          const fitAngle = Math.min(verticalFov, Math.atan(Math.tan(verticalFov) * camera.aspect));
          const distance = (1.04 * radius) / Math.sin(fitAngle);
          camera.position.copy(new Vector3(0.8, 0.55, 1).normalize().multiplyScalar(distance));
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
          glb: async () => {
            const { GLTFExporter } = await import('three/addons/exporters/GLTFExporter.js');
            const output = await new GLTFExporter().parseAsync(normalized, {
              binary: true,
              maxTextureSize: 2048,
              onlyVisible: true,
            });
            if (!(output instanceof ArrayBuffer) || output.byteLength > 16 * 1024 * 1024)
              throw new Error('Studio model exceeds the GLB size limit.');
            return output;
          },
          zoom: (factor) => {
            if (!controls) return;
            const direction = camera.position.clone().sub(controls.target);
            const distance = Math.max(
              controls.minDistance,
              Math.min(controls.maxDistance, direction.length() * factor),
            );
            camera.position.copy(controls.target).add(direction.setLength(distance));
            controls.update();
            invalidate();
          },
          grid: (show) => {
            floor.visible = show;
            invalidate();
          },
          wire: (show) => {
            (alternate ?? neutral).wireframe = show;
            invalidate();
          },
        };
        setStatus('');
        setReady(true);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        release();
        setReady(false);
        setStatus(
          appearance >= 0 && error instanceof Error
            ? error.message
            : 'The model could not be parsed or WebGL is unavailable.',
        );
      });

    return () => {
      controller.abort();
      release();
    };
  }, [id, extension, appearance, compact, lowFill]);

  if (compact) {
    return <div ref={host} className="preview-model preview-model--compact" data-ready={ready} />;
  }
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
      {appearances.length > 0 && (
        <div className="preview-controls">
          <label>
            Appearance{' '}
            <select
              value={appearance}
              onChange={(event) => {
                setReady(false);
                setGridVisible(false);
                setWire(false);
                setStatus('Loading model?');
                setAppearance(Number(event.target.value));
              }}
            >
              <option value={-1}>Geometry only</option>
              {appearances.map((variant, index) => (
                <option key={variant.label} value={index}>
                  {variant.label}
                </option>
              ))}
            </select>
          </label>
          <Button
            variant="secondary"
            disabled={!ready}
            onClick={async () => {
              try {
                const glb = await actions.current?.glb();
                if (!glb) return;
                const link = document.createElement('a');
                const url = URL.createObjectURL(new Blob([glb], { type: 'model/gltf-binary' }));
                link.href = url;
                link.download = 'arca-studio-preview.glb';
                link.click();
                window.setTimeout(() => URL.revokeObjectURL(url), 1000);
                setArtifactStatus('GLB preview ready');
              } catch {
                setArtifactStatus('GLB preview unavailable');
              }
            }}
          >
            Save GLB preview
          </Button>
          {artifactStatus && <span role="status">{artifactStatus}</span>}
        </div>
      )}
      {ready && (
        <div className="preview-controls">
          <Button variant="secondary" onClick={() => actions.current?.zoom(0.8)}>
            Zoom in
          </Button>
          <Button variant="secondary" onClick={() => actions.current?.zoom(1.25)}>
            Zoom out
          </Button>
          <label>
            Studio background{' '}
            <select value={backdrop} onChange={(event) => setBackdrop(event.target.value)}>
              <option value="mist">Studio Mist</option>
              <option value="lilac">Lilac</option>
              <option value="turquoise">Turquoise</option>
            </select>
          </label>
        </div>
      )}
      <div
        ref={host}
        className="preview-model preview-model--studio"
        data-backdrop={backdrop}
        hidden={!ready && !status.startsWith('Loading')}
      />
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
