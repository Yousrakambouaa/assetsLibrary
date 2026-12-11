import { type ReactNode, type RefObject, useMemo, useRef } from 'react';
import type { Group, Mesh } from 'three';
import { useFrame, useThree } from '@react-three/fiber';
import { PerspectiveCamera, RoundedBox, View } from '@react-three/drei';
import type { ExhibitArtifactKind } from './category-exhibits';

type ModelKind = Extract<
  ExhibitArtifactKind,
  'collectible' | 'prefab' | 'material' | 'shader' | 'diorama' | 'mystery'
>;

function Lighting() {
  return (
    <>
      <ambientLight intensity={1.35} />
      <directionalLight position={[-3, 5, 6]} intensity={2.5} />
      <directionalLight position={[4, 2, -3]} intensity={0.9} color="#FFD23F" />
    </>
  );
}

function Shadow() {
  return (
    <mesh rotation-x={-Math.PI / 2} position={[0, -1.18, 0]} scale={[1.8, 1, 0.72]}>
      <circleGeometry args={[1, 40]} />
      <meshBasicMaterial color="#202020" transparent opacity={0.2} depthWrite={false} />
    </mesh>
  );
}

function MotionGroup({
  active,
  children,
  floating = false,
}: {
  active: boolean;
  children: ReactNode;
  floating?: boolean;
}) {
  const group = useRef<Group>(null);
  const invalidate = useThree((state) => state.invalidate);

  useFrame((_, delta) => {
    const object = group.current;
    if (!object) return;
    const targetY = active ? -0.28 : 0;
    const targetFloat = active && floating ? 0.1 : 0;
    const factor = 1 - Math.exp(-delta * 8);
    object.rotation.y += (targetY - object.rotation.y) * factor;
    object.position.y += (targetFloat - object.position.y) * factor;
    if (
      Math.abs(targetY - object.rotation.y) > 0.004 ||
      Math.abs(targetFloat - object.position.y) > 0.004
    )
      invalidate();
  });

  return <group ref={group}>{children}</group>;
}

function Robot({ active }: { active: boolean }) {
  return (
    <MotionGroup active={active} floating>
      <Shadow />
      <group position={[0, -0.02, 0]}>
        <RoundedBox
          args={[1.24, 1.2, 0.82]}
          radius={0.18}
          smoothness={3}
          position={[0, 0.25, 0]}
          castShadow
        >
          <meshStandardMaterial color="#13C4CF" roughness={0.45} />
        </RoundedBox>
        <RoundedBox
          args={[0.88, 0.74, 0.74]}
          radius={0.18}
          smoothness={4}
          position={[0, 1.12, 0.04]}
          castShadow
        >
          <meshStandardMaterial color="#C4F04D" roughness={0.32} />
        </RoundedBox>
        {[-0.2, 0.2].map((x) => (
          <mesh key={x} position={[x, 1.17, 0.42]}>
            <sphereGeometry args={[0.065, 18, 14]} />
            <meshStandardMaterial color="#202020" />
          </mesh>
        ))}
        <mesh position={[0, 1.53, 0]}>
          <cylinderGeometry args={[0.035, 0.035, 0.27, 12]} />
          <meshStandardMaterial color="#202020" />
        </mesh>
        <mesh position={[0, 1.7, 0]}>
          <sphereGeometry args={[0.11, 20, 16]} />
          <meshStandardMaterial color="#E52B91" metalness={0.2} roughness={0.3} />
        </mesh>
        <mesh position={[0, 0.29, 0.43]}>
          <circleGeometry args={[0.21, 24]} />
          <meshStandardMaterial color="#FFD23F" emissive="#FF633C" emissiveIntensity={0.22} />
        </mesh>
        {[-1, 1].map((side) => (
          <group key={side} position={[side * 0.8, 0.36, 0]} rotation-z={side * -0.18}>
            <RoundedBox args={[0.28, 0.84, 0.3]} radius={0.11} smoothness={3} castShadow>
              <meshStandardMaterial color="#FF633C" roughness={0.5} />
            </RoundedBox>
            <mesh position={[0, -0.46, 0.05]}>
              <sphereGeometry args={[0.18, 18, 14]} />
              <meshStandardMaterial color="#FFD23F" />
            </mesh>
          </group>
        ))}
        {[-0.33, 0.33].map((x) => (
          <RoundedBox
            key={x}
            args={[0.35, 0.52, 0.36]}
            radius={0.12}
            smoothness={3}
            position={[x, -0.68, 0]}
            castShadow
          >
            <meshStandardMaterial color="#008DC4" roughness={0.5} />
          </RoundedBox>
        ))}
      </group>
    </MotionGroup>
  );
}

function Prefab({ active }: { active: boolean }) {
  return (
    <MotionGroup active={active}>
      <Shadow />
      <group position={[0, -0.36, 0]}>
        <RoundedBox args={[1.8, 0.2, 1.5]} radius={0.08} smoothness={2}>
          <meshStandardMaterial color="#B69CFF" roughness={0.7} />
        </RoundedBox>
        <RoundedBox
          args={[1.12, 1.06, 0.95]}
          radius={0.06}
          smoothness={2}
          position={[0, 0.62, 0]}
          castShadow
        >
          <meshStandardMaterial color="#EAE6F2" roughness={0.82} />
        </RoundedBox>
        <mesh position={[0, 1.28, 0]} rotation-y={Math.PI / 4}>
          <coneGeometry args={[0.94, 0.74, 4]} />
          <meshStandardMaterial color="#FF633C" roughness={0.72} />
        </mesh>
        <mesh position={[0, 0.4, 0.49]} castShadow>
          <boxGeometry args={[0.38, 0.66, 0.12]} />
          <meshStandardMaterial color="#202020" roughness={0.8} />
        </mesh>
        <mesh position={[0, 0.4, 0.56]}>
          <planeGeometry args={[0.27, 0.55]} />
          <meshStandardMaterial color="#008DC4" roughness={0.58} />
        </mesh>
        <mesh position={[0.09, 0.4, 0.63]}>
          <sphereGeometry args={[0.035, 12, 10]} />
          <meshStandardMaterial color="#FFD23F" metalness={0.48} roughness={0.28} />
        </mesh>
        {[-0.34, 0.34].map((x) => (
          <group key={x} position={[x, 0.78, 0.49]}>
            <mesh position={[0, 0, -0.015]} castShadow>
              <boxGeometry args={[0.3, 0.3, 0.08]} />
              <meshStandardMaterial color="#202020" roughness={0.74} />
            </mesh>
            <mesh position={[0, 0, 0.035]}>
              <planeGeometry args={[0.23, 0.23]} />
              <meshStandardMaterial color="#13C4CF" emissive="#FFD23F" emissiveIntensity={0.12} />
            </mesh>
            <mesh position={[0, 0, 0.045]}>
              <boxGeometry args={[0.035, 0.23, 0.025]} />
              <meshStandardMaterial color="#FFD23F" />
            </mesh>
          </group>
        ))}
        <mesh position={[0.56, 0.4, -0.12]}>
          <boxGeometry args={[0.32, 0.38, 0.3]} />
          <meshStandardMaterial color="#FFD23F" />
        </mesh>
        <mesh position={[0.34, 1.32, -0.2]} castShadow>
          <boxGeometry args={[0.26, 0.65, 0.3]} />
          <meshStandardMaterial color="#008DC4" roughness={0.82} />
        </mesh>
        <mesh position={[0, 0.12, 0.98]} rotation-x={-0.18}>
          <boxGeometry args={[0.72, 0.08, 0.78]} />
          <meshStandardMaterial color="#42AD53" roughness={1} />
        </mesh>
        {[-0.27, 0.27].map((x) => (
          <group key={x} position={[x, 0.13, 0.91]}>
            <mesh position={[0, 0.17, 0]}>
              <sphereGeometry args={[0.16, 12, 10]} />
              <meshStandardMaterial color={x < 0 ? '#C4F04D' : '#42AD53'} roughness={0.9} />
            </mesh>
            <mesh position={[0, 0.1, 0.11]}>
              <sphereGeometry args={[0.045, 10, 8]} />
              <meshStandardMaterial color="#E52B91" />
            </mesh>
          </group>
        ))}
      </group>
    </MotionGroup>
  );
}

function MaterialSphere({ active, shader = false }: { active: boolean; shader?: boolean }) {
  const ref = useRef<Mesh>(null);
  const invalidate = useThree((state) => state.invalidate);
  const material = useMemo(
    () =>
      shader
        ? {
            color: '#B69CFF',
            roughness: 0.14,
            metalness: 0.56,
            clearcoat: 1,
            clearcoatRoughness: 0.12,
          }
        : { color: '#42AD53', roughness: 0.3, metalness: 0.18 },
    [shader],
  );

  useFrame((_, delta) => {
    if (!ref.current || !active) return;
    ref.current.rotation.y += delta * 0.55;
    invalidate();
  });

  return (
    <group position={[0, -0.1, 0]}>
      <Shadow />
      <mesh ref={ref} castShadow>
        <sphereGeometry args={[1.12, 48, 36]} />
        <meshPhysicalMaterial {...material} />
      </mesh>
      <mesh rotation-x={-Math.PI / 2} position={[0, -0.92, 0]}>
        <torusGeometry args={[1.33, 0.045, 10, 56]} />
        <meshStandardMaterial color={shader ? '#E52B91' : '#FFD23F'} metalness={0.2} />
      </mesh>
    </group>
  );
}

function Diorama({ active }: { active: boolean }) {
  return (
    <MotionGroup active={active}>
      <Shadow />
      <group position={[0, -0.76, 0]} rotation-y={-0.32}>
        <mesh rotation-x={-Math.PI / 2} castShadow>
          <cylinderGeometry args={[1.68, 1.54, 0.42, 7]} />
          <meshStandardMaterial color="#42AD53" flatShading roughness={1} />
        </mesh>
        <mesh position={[-0.45, 0.24, 0.16]} castShadow>
          <boxGeometry args={[0.55, 0.88, 0.54]} />
          <meshStandardMaterial color="#E52B91" roughness={0.8} />
        </mesh>
        <mesh position={[-0.45, 0.76, 0.16]} rotation-y={Math.PI / 4} castShadow>
          <coneGeometry args={[0.48, 0.48, 4]} />
          <meshStandardMaterial color="#FFD23F" flatShading />
        </mesh>
        <mesh position={[0.46, 0.15, -0.08]} castShadow>
          <boxGeometry args={[0.66, 0.72, 0.6]} />
          <meshStandardMaterial color="#13C4CF" roughness={0.8} />
        </mesh>
        <mesh position={[0.46, 0.58, -0.08]} rotation-y={Math.PI / 4} castShadow>
          <coneGeometry args={[0.54, 0.4, 4]} />
          <meshStandardMaterial color="#FF633C" flatShading />
        </mesh>
        {[-1.05, 0.98].map((x, i) => (
          <group key={x} position={[x, 0.14, i === 0 ? -0.3 : 0.44]}>
            <mesh position={[0, 0.3, 0]} castShadow>
              <cylinderGeometry args={[0.075, 0.12, 0.62, 8]} />
              <meshStandardMaterial color="#8F563B" />
            </mesh>
            {[0.48, 0.7, 0.91].map((height, j) => (
              <mesh key={height} position={[0, height, 0]} castShadow>
                <coneGeometry args={[0.38 - j * 0.06, 0.52, 7]} />
                <meshStandardMaterial color={j === 1 ? '#C4F04D' : '#42AD53'} flatShading />
              </mesh>
            ))}
          </group>
        ))}
        <mesh position={[0.04, 0.5, 0.63]}>
          <sphereGeometry args={[0.24, 24, 18]} />
          <meshStandardMaterial color="#FFD23F" emissive="#FF633C" emissiveIntensity={0.35} />
        </mesh>
        <mesh position={[-0.04, 0.16, 0.8]} rotation-x={-0.13}>
          <boxGeometry args={[0.88, 0.04, 0.22]} />
          <meshStandardMaterial color="#008DC4" />
        </mesh>
        {[-0.85, -0.2, 0.88].map((x, i) => (
          <mesh key={x} position={[x, 0.27, i === 1 ? 0.8 : -0.7]} rotation-x={-Math.PI / 2}>
            <circleGeometry args={[0.12, 12]} />
            <meshStandardMaterial color={i === 1 ? '#E52B91' : '#C4F04D'} />
          </mesh>
        ))}
      </group>
    </MotionGroup>
  );
}

function MysteryBox({ active }: { active: boolean }) {
  const lid = useRef<Group>(null);
  const invalidate = useThree((state) => state.invalidate);
  useFrame((_, delta) => {
    if (!lid.current) return;
    const target = active ? -0.52 : 0.04;
    const factor = 1 - Math.exp(-delta * 8);
    lid.current.rotation.x += (target - lid.current.rotation.x) * factor;
    if (Math.abs(target - lid.current.rotation.x) > 0.004) invalidate();
  });

  return (
    <group position={[0, -0.15, 0]}>
      <Shadow />
      <group position={[0, -0.05, 0]}>
        <RoundedBox
          args={[2.05, 1.52, 1.55]}
          radius={0.12}
          smoothness={3}
          position={[0, 0.15, 0]}
          castShadow
        >
          <meshStandardMaterial color="#FF633C" roughness={0.62} />
        </RoundedBox>
        <RoundedBox
          args={[2.13, 0.2, 1.64]}
          radius={0.06}
          smoothness={2}
          position={[0, 0.18, 0.02]}
        >
          <meshStandardMaterial color="#FFD23F" roughness={0.55} />
        </RoundedBox>
        <group ref={lid} position={[0, 0.94, -0.7]}>
          <RoundedBox
            args={[2.3, 0.24, 1.72]}
            radius={0.08}
            smoothness={3}
            position={[0, 0.1, 0.76]}
            castShadow
          >
            <meshStandardMaterial color="#C4F04D" roughness={0.45} />
          </RoundedBox>
          <mesh position={[-0.5, 0.24, 0.76]} rotation-z={0.12}>
            <circleGeometry args={[0.19, 24]} />
            <meshStandardMaterial color="#E52B91" />
          </mesh>
          <mesh position={[0.5, 0.24, 0.76]} rotation-z={-0.12}>
            <circleGeometry args={[0.15, 24]} />
            <meshStandardMaterial color="#008DC4" />
          </mesh>
          <mesh position={[0, 0.25, 0.76]}>
            <boxGeometry args={[0.34, 0.08, 0.12]} />
            <meshStandardMaterial color="#202020" />
          </mesh>
        </group>
        <mesh position={[0, 0.25, 0.79]}>
          <boxGeometry args={[0.74, 0.55, 0.08]} />
          <meshStandardMaterial color="#B69CFF" />
        </mesh>
        <mesh position={[0, 0.25, 0.84]}>
          <torusGeometry args={[0.15, 0.045, 8, 20, Math.PI * 1.45]} />
          <meshStandardMaterial color="#202020" />
        </mesh>
      </group>
    </group>
  );
}

function Scene({ kind, active }: { kind: ModelKind; active: boolean }) {
  return (
    <>
      <PerspectiveCamera makeDefault position={[0, 0, 6]} fov={35} near={0.1} far={40} />
      <Lighting />
      {kind === 'collectible' && <Robot active={active} />}
      {kind === 'prefab' && <Prefab active={active} />}
      {(kind === 'material' || kind === 'shader') && (
        <MaterialSphere active={active} shader={kind === 'shader'} />
      )}
      {kind === 'diorama' && <Diorama active={active} />}
      {kind === 'mystery' && <MysteryBox active={active} />}
    </>
  );
}

export default function ThreeArtwork({
  kind,
  active,
  viewRef,
}: {
  kind: ModelKind;
  active: boolean;
  viewRef: RefObject<HTMLElement | null>;
}) {
  return (
    <View
      ref={viewRef}
      className="exhibition-webgl-view"
      style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}
      frames={Infinity}
      index={2}
    >
      <Scene kind={kind} active={active} />
    </View>
  );
}
