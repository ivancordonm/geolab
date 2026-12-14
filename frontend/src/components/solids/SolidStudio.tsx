import { useRef, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import type { OrbitControls as Controls } from "three-stdlib";
import { ArrowLeft, RotateCcw } from "lucide-react";
import { useTranslation } from "react-i18next";
import { measureSolid, type Solid } from "../../geometry/solid";
import { CanvasBoundary } from "../CanvasBoundary";
import { SolidMesh } from "./SolidMesh";

const storageKey = "geolab.solid.v1";
const defaults: Solid[] = [
  { kind: "sphere", radius: 2 },
  { kind: "cylinder", radius: 2, height: 5 },
  { kind: "cone", radius: 2, height: 5 },
  { kind: "prism", width: 4, depth: 3, height: 2 },
];
const formulas = {
  sphere: ["4πr²", "4πr³ / 3"],
  cylinder: ["2πr(r + h)", "πr²h"],
  cone: ["πr(r + √(r² + h²))", "πr²h / 3"],
  prism: ["2(wd + wh + dh)", "wdh"],
};
const dimensions = ["radius", "width", "depth", "height"] as const;
const field = "mt-1 w-full rounded-lg border border-edge bg-surface px-3 py-2 text-content";

function restore(): Solid {
  try {
    const saved = localStorage.getItem(storageKey);
    if (saved) {
      const value = JSON.parse(saved);
      measureSolid(value);
      return value;
    }
  } catch {
    // Invalid data or unavailable storage must not block the viewer.
  }
  return defaults[0];
}

export default function SolidStudio({ onExit }: { onExit: () => void }) {
  const { t, i18n } = useTranslation();
  const controls = useRef<Controls>(null);
  const [solid, setSolid] = useState(restore);
  const [invalid, setInvalid] = useState(false);
  const [notSaved, setNotSaved] = useState(false);
  const { area, volume } = measureSolid(solid);
  const [areaFormula, volumeFormula] = formulas[solid.kind];
  const format = (value: number) => value.toLocaleString(i18n.language, {
    maximumSignificantDigits: 8,
    notation: value < 1e-5 || value >= 1e10 ? "scientific" : "standard",
  });
  const fallback = <p role="alert">{t("surface.webgl")}</p>;

  function update(next: Solid) {
    try {
      measureSolid(next);
    } catch {
      setInvalid(true);
      return;
    }
    setInvalid(false);
    setSolid(next);
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
      setNotSaved(false);
    } catch {
      setNotSaved(true);
    }
  }

  return (
    <div className="flex h-full flex-col text-content sm:flex-row">
      <aside className="max-h-[48vh] space-y-4 overflow-y-auto border-edge bg-surface p-4 shadow-card sm:max-h-full sm:w-72 sm:shrink-0 sm:border-r">
        <button className="flex items-center gap-2 text-sm text-muted hover:text-content" onClick={onExit}>
          <ArrowLeft size={16} />{t("surface.back")}
        </button>
        <h1 className="text-xl font-semibold">{t("solid.title")}</h1>
        <label className="block text-sm">{t("solid.kind")}
          <select className={field} value={solid.kind} onChange={event => {
            const next = defaults.find(option => option.kind === event.target.value);
            if (next) update(next);
          }}>
            {defaults.map(({ kind }) => <option key={kind} value={kind}>{t(`solid.${kind}`)}</option>)}
          </select>
        </label>
        <form key={solid.kind} className="space-y-3" onSubmit={event => event.preventDefault()}
          onChange={event => {
            const next = { ...solid };
            new FormData(event.currentTarget).forEach((value, key) => {
              Object.assign(next, { [key]: Number(value) });
            });
            update(next);
          }}>
          {dimensions.map(key => Object.hasOwn(solid, key) && (
            <label key={key} className="block text-sm">{t(`solid.${key}`)}
              <input className={field} name={key} type="number" step="any" min="0" required
                defaultValue={Reflect.get(solid, key)} />
            </label>
          ))}
        </form>
        {invalid && <p role="alert" className="text-sm text-red-600">{t("solid.invalid")}</p>}
        {notSaved && <p role="status">{t("solid.notSaved")}</p>}
        <dl aria-live="polite" className="space-y-4 border-t border-edge pt-4">
          <div>
            <dt className="text-sm">{t("solid.area")}</dt>
            <dd className="text-xl font-semibold">{format(area)} u²</dd>
            <dd className="text-sm text-muted">{areaFormula}</dd>
          </div>
          <div>
            <dt className="text-sm">{t("solid.volume")}</dt>
            <dd className="text-xl font-semibold">{format(volume)} u³</dd>
            <dd className="text-sm text-muted">{volumeFormula}</dd>
          </div>
        </dl>
      </aside>
      <div className="relative min-h-0 min-w-0 flex-1 overflow-hidden">
        <CanvasBoundary fallback={fallback}>
          <Canvas camera={{ position: [4, 3, 5], fov: 45 }} frameloop="demand" fallback={fallback}>
            <ambientLight intensity={1.2} />
            <directionalLight position={[3, 6, 4]} intensity={2} />
            <SolidMesh solid={solid} />
            <OrbitControls ref={controls} makeDefault minDistance={3} maxDistance={25} />
          </Canvas>
        </CanvasBoundary>
        <button className="absolute right-4 top-4 flex items-center gap-2 rounded-lg border border-edge bg-surface p-2 text-xs"
          onClick={() => controls.current?.reset()}>
          <RotateCcw size={14} />{t("common.resetView")}
        </button>
        <p className="pointer-events-none absolute inset-x-2 bottom-3 text-center text-xs text-muted">{t("surface.hint")} · {t("solid.autoFit")}</p>
      </div>
    </div>
  );
}
