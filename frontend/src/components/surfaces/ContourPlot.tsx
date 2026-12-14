import { useTranslation } from "react-i18next";
import type { BivariateDefinition } from "../../geometry/bivariate";
import type { ContourData } from "../../geometry/contours";

const colors = ["#2563eb", "#0d9488", "#db2777", "#d97706", "#9333ea",
  "#0891b2", "#dc2626", "#65a30d", "#6366f1", "#a16207"];
const format = (value: number) => Number(value.toPrecision(4));

export function ContourPlot({ contours, definition }: {
  contours: ContourData;
  definition: BivariateDefinition;
}) {
  const { t } = useTranslation();
  const { curves, dx, dy } = contours;
  const { x: [left, right], y: [bottom, top] } = definition.domain;
  const span = Math.max(right - left, top - bottom);
  const width = (right - left) / span * 500;
  const height = (top - bottom) / span * 500;
  const x = (v: number) => (v - left) / span * 500;
  const y = (v: number) => (top - v) / span * 500;
  const visible = curves.some(curve => curve.segments.length);
  return (
    <figure className="flex h-full flex-col items-center gap-2 p-3">
      <figcaption className="max-w-full truncate font-mono text-sm">f(x,y) = {definition.expression}</figcaption>
      <div className="flex max-h-[25%] flex-wrap justify-center gap-3 overflow-auto text-xs">
        {curves.map(({ level, segments }, i) => (
          <span key={level} className="flex items-center gap-1">
            <span className="h-1 w-4 rounded" style={{ backgroundColor: colors[i] }} />
            c = {level}{!segments.length && ` (${t("surface.no_trace")})`}
          </span>
        ))}
      </div>
      {visible ? (
        <svg role="img" aria-label={t("surface.contours")} className="min-h-0 w-full flex-1"
          viewBox={`-98 -32 ${width + 168} ${height + 90}`} fill="currentColor" fontSize="16">
          <rect width={width} height={height} fill="none" stroke="currentColor" opacity=".35" />
          {left <= 0 && right >= 0 && <line x1={x(0)} x2={x(0)} y2={height} stroke="currentColor" opacity=".45" />}
          {bottom <= 0 && top >= 0 && <line y1={y(0)} y2={y(0)} x2={width} stroke="currentColor" opacity=".45" />}
          <text x="-10" y="5" textAnchor="end">{format(top)}</text>
          <text x="-10" y={height + 5} textAnchor="end">{format(bottom)}</text>
          <text y={height + 24} textAnchor="middle">{format(left)}</text>
          <text x={width} y={height + 24} textAnchor="middle">{format(right)}</text>
          <text y="-12">y</text><text x={width + 12} y={height}>x</text>
          {curves.map(({ level, segments }, i) => {
            if (!segments.length) return null;
            let path = "";
            for (let k = 0; k < segments.length; k += 4) {
              path += `M${x(segments[k])} ${y(segments[k + 1])}L${x(segments[k + 2])} ${y(segments[k + 3])}`;
            }
            return <path key={level} d={path} fill="none" stroke={colors[i]} strokeWidth="2" strokeLinecap="round">
              <title>f(x,y) = {level}</title>
            </path>;
          })}
        </svg>
      ) : <p role="status" className="my-auto text-sm">{t("surface.empty_contours")}</p>}
      <p className="text-center text-xs text-muted">
        {t("surface.spacing")} · Δx = {format(dx)} · Δy = {format(dy)}
      </p>
    </figure>
  );
}
