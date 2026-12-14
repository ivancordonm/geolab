import { Html, Line } from "@react-three/drei";
import { DoubleSide } from "three";
import type { SurfaceData } from "../../geometry/surface";
import type { BivariateDefinition } from "../../geometry/bivariate";

type Point = [number, number, number];

function Axis({ from, to, label, color }: { from: Point; to: Point; label: string; color: string }) {
  return <>
    <Line points={[from, to]} color={color} lineWidth={2} />
    <Html position={to} center style={{ pointerEvents: "none" }}>
      <span className="whitespace-nowrap rounded bg-surface px-1 text-xs font-semibold text-content">{label}</span>
    </Html>
  </>;
}

export function SurfaceMesh({ surface, domain }: {
  surface: SurfaceData; domain: BivariateDefinition["domain"];
}) {
  const { positions, indices, colors, minZ, maxZ } = surface;
  const corner: Point = [-1, -1, 1];
  return <>
    <mesh>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[positions, 3]} />
        <bufferAttribute attach="attributes-color" args={[colors, 3]} />
        <bufferAttribute attach="index" args={[indices, 1]} />
      </bufferGeometry>
      <meshStandardMaterial side={DoubleSide} vertexColors flatShading roughness={0.75} />
    </mesh>
    <gridHelper args={[2, 10, "#64748b", "#94a3b8"]} position={[0, -1.005, 0]} />
    <Axis from={corner} to={[1.18, -1, 1]} color="#ef6464" label={`x · ${domain.x[1]}`} />
    <Axis from={corner} to={[-1, -1, -1.18]} color="#10b981" label={`y · ${domain.y[1]}`} />
    <Axis from={corner} to={[-1, 1.18, 1]} color="#5890ef" label="z" />
    <Html position={corner} center style={{ pointerEvents: "none" }}>
      <span className="whitespace-nowrap rounded bg-surface px-1 text-xs text-muted">
        ({domain.x[0]}, {domain.y[0]}, {minZ === maxZ ? "–" : Number(minZ.toPrecision(4))})
      </span>
    </Html>
  </>;
}
