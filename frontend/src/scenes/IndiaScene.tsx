import { useMemo, useRef, useState } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { Float, Line, PerformanceMonitor, Sparkles } from '@react-three/drei';
import { Bloom, EffectComposer } from '@react-three/postprocessing';
import * as THREE from 'three';

// A simplified, recognisable outline of mainland India, drawn in local map coordinates.
const INDIA = [
  [-0.48, 1.42], [-0.18, 1.55], [0.08, 1.48], [0.30, 1.37], [0.48, 1.18],
  [0.62, 1.08], [0.83, 1.12], [0.98, 1.02], [1.13, 0.91], [1.30, 0.90],
  [1.22, 0.76], [1.02, 0.72], [0.94, 0.57], [0.78, 0.48], [0.72, 0.25],
  [0.62, 0.05], [0.53, -0.20], [0.44, -0.48], [0.34, -0.78], [0.20, -1.10],
  [0.02, -1.42], [-0.12, -1.16], [-0.22, -0.88], [-0.42, -0.63], [-0.58, -0.39],
  [-0.72, -0.22], [-0.92, -0.10], [-1.02, 0.10], [-0.92, 0.31], [-0.88, 0.52],
  [-0.72, 0.72], [-0.68, 0.94], [-0.52, 1.10]
] as [number, number][];

function IndiaMesh() {
  const group = useRef<THREE.Group>(null);
  const geometry = useMemo(() => {
    const shape = new THREE.Shape();
    INDIA.forEach(([x, y], i) => i === 0 ? shape.moveTo(x, y) : shape.lineTo(x, y));
    shape.closePath();
    return new THREE.ExtrudeGeometry(shape, { depth: 0.12, bevelEnabled: true, bevelSegments: 3, steps: 1, bevelSize: 0.035, bevelThickness: 0.035 });
  }, []);
  const border = useMemo(() => {
    const pts = INDIA.map(([x, y]) => new THREE.Vector3(x, y, 0.17));
    pts.push(pts[0]);
    return pts;
  }, []);
  const markers = useMemo(() => [
    { p: [-0.48, 1.03, 0.23] as [number, number, number], c: '#ffb347', s: .055 }, // Kashmir
    { p: [-0.62, .36, .23] as [number, number, number], c: '#2dd4bf', s: .05 }, // Rajasthan
    { p: [.08, .13, .23] as [number, number, number], c: '#ffb347', s: .06 }, // central
    { p: [.42, -.55, .23] as [number, number, number], c: '#2dd4bf', s: .05 }, // east/south
    { p: [.12, -1.16, .23] as [number, number, number], c: '#ffb347', s: .055 }, // south
    { p: [1.06, .88, .23] as [number, number, number], c: '#2dd4bf', s: .045 }, // northeast
  ], []);
  useFrame((state, delta) => {
    if (group.current) {
      group.current.rotation.y = Math.sin(state.clock.elapsedTime * .22) * .13;
      group.current.rotation.z = Math.sin(state.clock.elapsedTime * .16) * .025;
      group.current.position.y = Math.sin(state.clock.elapsedTime * .45) * .045;
    }
  });
  return <group ref={group} rotation={[-.08, -.18, -.04]}>
    <mesh geometry={geometry}>
      <meshStandardMaterial color="#183d3b" metalness={.42} roughness={.38} emissive="#0d302f" emissiveIntensity={.5} />
    </mesh>
    <Line points={border} color="#9ad8c5" lineWidth={1.4} transparent opacity={.85} />
    <Line points={[[-.48,1.03,.24],[.08,.13,.24],[.42,-.55,.24],[.12,-1.16,.24]]} color="#ffb347" lineWidth={1} transparent opacity={.65} dashed dashSize={.055} gapSize={.04}/>
    {markers.map((m, i) => <group key={i} position={m.p}>
      <mesh><sphereGeometry args={[m.s * 2.5, 20, 20]}/><meshBasicMaterial color={m.c} transparent opacity={.12}/></mesh>
      <mesh><sphereGeometry args={[m.s, 20, 20]}/><meshBasicMaterial color={m.c}/></mesh>
    </group>)}
    <mesh position={[0, 0, -.08]}><shapeGeometry args={[new THREE.Shape(INDIA.map(([x,y],i)=>i===0?new THREE.Vector2(x,y):new THREE.Vector2(x,y)))]}/><meshBasicMaterial color="#2dd4bf" wireframe transparent opacity={.06}/></mesh>
  </group>;
}
function Scene() {
  const [dpr, setDpr] = useState(1.25);
  return <Canvas dpr={dpr} camera={{ position: [0, 0, 4.5], fov: 38 }} gl={{ alpha: true, antialias: true, powerPreference: 'high-performance' }}>
    <PerformanceMonitor onDecline={() => setDpr(.85)} onIncline={() => setDpr(1.5)} />
    <ambientLight intensity={1.2}/>
    <directionalLight position={[2, 3, 4]} intensity={2.4} color="#ffe0ae" />
    <pointLight position={[-3, -2, 2]} intensity={1.7} color="#2dd4bf" />
    <Float speed={1.15} rotationIntensity={.08} floatIntensity={.25}><IndiaMesh /></Float>
    <Sparkles count={85} scale={[3.8, 4.2, 1.5]} size={1.25} speed={.2} color="#ffcf91" />
    <EffectComposer><Bloom intensity={.72} luminanceThreshold={.2} luminanceSmoothing={.8}/></EffectComposer>
  </Canvas>;
}
export default function IndiaScene() { return <div className="india-scene"><Scene/></div>; }
