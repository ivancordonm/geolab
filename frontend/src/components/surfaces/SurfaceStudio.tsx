import { Component, type ReactNode, useEffect, useRef, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import type { OrbitControls as Controls } from "three-stdlib";
import { ArrowLeft, RotateCcw } from "lucide-react";
import { useTranslation } from "react-i18next";
import type { BivariateDefinition } from "../../geometry/bivariate";
import type { SurfaceData } from "../../geometry/surface";
import type { ContourData } from "../../geometry/contours";
import type { PlotRequest } from "./surface.worker";
import { ContourPlot } from "./ContourPlot";
import { SurfaceMesh } from "./SurfaceMesh";

class CanvasBoundary extends Component<{ children: ReactNode; fallback: ReactNode }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() { return this.state.failed ? this.props.fallback : this.props.children; }
}

const initial: BivariateDefinition = {
  version: 1, expression: "sin(x)*cos(y)", domain: { x: [-5, 5], y: [-5, 5] }, parameters: {},
};
const field = "w-full min-w-0 rounded-lg border border-edge bg-surface px-2 py-1.5 font-mono text-sm text-content";
const errors = ["invalid_definition", "invalid_expression", "invalid_resolution", "complexity_limit", "empty_surface", "invalid_levels"] as const;

export default function SurfaceStudio({ onExit }: { onExit: () => void }) {
  const { t } = useTranslation();
  const controls = useRef<Controls>(null);
  const [request, setRequest] = useState<PlotRequest>({ definition: initial, resolution: 65 });
  const contourMode = request.levels !== undefined;
  const [contours, setContours] = useState<ContourData>();
  const [plot, setPlot] = useState<{ id: number; surface: SurfaceData; definition: BivariateDefinition }>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);

  useEffect(() => {
    const fail = (reason: string) => {
      const code = errors.find(key => key === reason) ?? "failed";
      setError(code);
      setBusy(false);
    };
    let worker: Worker;
    try {
      worker = new Worker(new URL("./surface.worker.ts", import.meta.url), { type: "module" });
    } catch {
      fail("failed");
      return;
    }
    worker.onmessage = ({ data }) => {
      if (data.contours) {
        setContours(data.contours);
        setBusy(false);
      } else if (data.surface) {
        setPlot(previous => ({ id: (previous?.id ?? 0) + 1, surface: data.surface, definition: request.definition }));
        setBusy(false);
      } else fail(data.error);
      worker.terminate();
    };
    worker.onerror = () => { fail("failed"); worker.terminate(); };
    worker.postMessage(request);
    return () => worker.terminate();
  }, [request]);

  function calculate(form: HTMLFormElement, asContours = contourMode) {
    const data = new FormData(form);
    setContours(undefined);
    if (asContours) setPlot(undefined);
    const number = (name: string) => Number(data.get(name) || NaN);
    setError("");
    setBusy(true);
    setRequest({
      definition: {
        ...initial, expression: String(data.get("expression")),
        domain: { x: [number("xmin"), number("xmax")], y: [number("ymin"), number("ymax")] },
      },
      resolution: number("resolution"),
      levels: asContours ? String(data.get("levels")) : undefined,
    });
  }

  return (
    <div className="flex h-full flex-col text-content sm:flex-row">
      <form onSubmit={event => { event.preventDefault(); calculate(event.currentTarget); }}
        onChange={event => { if (contourMode) calculate(event.currentTarget); }} noValidate className="max-h-[48vh] space-y-4 overflow-y-auto border-edge bg-surface p-4 shadow-card sm:max-h-full sm:w-72 sm:shrink-0 sm:border-r">
        <button type="button" className="flex items-center gap-2 text-sm text-muted hover:text-content" onClick={onExit}>
          <ArrowLeft size={16} />{t("surface.back")}
        </button>
        <h1 className="text-xl font-semibold">{t("surface.title")}</h1>
        <div className="flex rounded-lg border border-edge p-1 text-sm">
          {[false, true].map(mode => (
            <button type="button" key={String(mode)} aria-pressed={mode === contourMode}
              className="flex-1 rounded-md py-1.5 aria-pressed:bg-brand-600 aria-pressed:text-white"
              onClick={event => calculate(event.currentTarget.form!, mode)}>
              {mode ? t("surface.contours") : "3D"}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 whitespace-nowrap font-mono">
          z = <input className={field} name="expression" defaultValue={initial.expression} spellCheck={false} />
        </label>
        <label hidden={!contourMode} className="text-sm">
          {t("surface.levels")}
          <input className={field} name="levels" defaultValue="-0.5, 0, 0.5" maxLength={256} />
        </label>
        <fieldset>
          <legend className="mb-1 text-sm font-medium">{t("surface.domain")}</legend>
          <div className="grid grid-cols-2 gap-2">
            {(["x", "y"] as const).map(axis => ["min", "max"].map((limit, index) => (
              <label key={axis + limit} className="text-xs text-muted">
                {axis} {limit}
                <input className={field} name={axis + limit} type="number" step="any" defaultValue={initial.domain[axis][index]} />
              </label>
            )))}
          </div>
        </fieldset>
        <label className="block text-sm">{t("surface.resolution")}
          <input className={field} name="resolution" type="number" min={3} max={128} defaultValue={65} />
        </label>
        <button className="w-full rounded-lg bg-brand-600 py-2 text-sm font-semibold text-white hover:bg-brand-700">
          {t("surface.plot")}
        </button>
        {busy && <p role="status">{t("surface.loading")}</p>}
        {error && <p role="alert" className="text-sm text-red-500">
          {t(`surface.${errors.find(key => key === error) ?? "failed"}`)} {plot && t("surface.previous")}
        </p>}
      </form>
      <div className="relative min-h-0 min-w-0 flex-1 overflow-hidden">
        {contours && <ContourPlot definition={request.definition} contours={contours} />}
        {plot && <>
          <CanvasBoundary fallback={<p role="alert">{t("surface.webgl")}</p>}>
          <Canvas camera={{ position: [3.8, 3, 4.5], fov: 40 }} frameloop="demand"
            fallback={<p role="alert">{t("surface.webgl")}</p>}>
            <ambientLight intensity={1.2} />
            <directionalLight position={[3, 6, 4]} intensity={2} />
            <SurfaceMesh key={plot.id} surface={plot.surface} domain={plot.definition.domain} />
            <OrbitControls ref={controls} makeDefault minDistance={1} maxDistance={25} />
          </Canvas>
          </CanvasBoundary>
          <div className="absolute inset-x-4 top-4 flex items-start justify-between gap-2">
            <div className="min-w-0 rounded-lg border border-edge bg-surface/90 p-2 text-xs">
              <p className="truncate font-mono">z = {plot.definition.expression}</p>
              <div className="my-1 h-1 rounded bg-linear-to-r from-blue-600 via-teal-400 to-amber-400" />
              <div className="flex justify-between gap-4 font-mono">
                {[plot.surface.minZ, plot.surface.maxZ].map((z, i) => <span key={i}>{Number(z.toPrecision(5))}</span>)}
              </div>
            </div>
            <button type="button" className="flex shrink-0 items-center gap-2 rounded-lg border border-edge bg-surface p-2 text-xs" onClick={() => controls.current?.reset()}>
              <RotateCcw size={14} />{t("common.resetView")}
            </button>
          </div>
          <p className="pointer-events-none absolute inset-x-2 bottom-3 text-center text-xs text-muted">
            {t("surface.hint")} · {t("surface.scales")}
          </p>
        </>}
      </div>
    </div>
  );
}
