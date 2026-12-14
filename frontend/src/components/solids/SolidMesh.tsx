import { CUBE } from "../../geometry/polyhedra/cube";
import type { Solid } from "../../geometry/solid";
import { PolyhedronMesh } from "../polyhedra/PolyhedronMesh";

const color = "#0d9488";

// Fit the longest dimension to three scene units, keeping all ratios intact.
export function SolidMesh({ solid }: { solid: Solid }) {
  if (solid.kind === "prism") {
    const { width, height, depth } = solid;
    const longest = Math.max(width, height, depth);
    // CUBE has unit circumradius, hence side length 2/√3.
    const side = (length: number) => (length / longest) * 1.5 * Math.sqrt(3);
    return (
      <group scale={[side(width), side(height), side(depth)]}>
        <PolyhedronMesh definition={CUBE} opacity={0.85} color={color} />
      </group>
    );
  }
  const height = solid.kind === "sphere" ? 0 : solid.height;
  const longest = Math.max(2 * solid.radius, height);
  const r = (solid.radius / longest) * 3;
  const h = (height / longest) * 3;
  return (
    <mesh>
      {solid.kind === "sphere" ? <sphereGeometry args={[r, 64, 32]} />
        : <cylinderGeometry args={[solid.kind === "cone" ? 0 : r, r, h, 64]} />}
      <meshStandardMaterial color={color} roughness={0.45} />
    </mesh>
  );
}
