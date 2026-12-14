import { sampleSurface } from "../../geometry/surface";
import { sampleContours } from "../../geometry/contours";
import type { BivariateDefinition } from "../../geometry/bivariate";

export type PlotRequest = { definition: BivariateDefinition; resolution: number; levels?: string };

self.onmessage = ({ data }: MessageEvent<PlotRequest>) => {
  try {
    if (data.levels !== undefined) {
      self.postMessage({ contours: sampleContours(data.definition, data.resolution, data.levels) });
      return;
    }
    const surface = sampleSurface(data.definition, data.resolution);
    self.postMessage({ surface }, { transfer: [
      surface.positions.buffer, surface.indices.buffer, surface.colors.buffer,
    ] });
  } catch (error) {
    self.postMessage({ error: error instanceof Error ? error.message : "failed" });
  }
};
