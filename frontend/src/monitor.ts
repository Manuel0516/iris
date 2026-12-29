import { grade, type Cube } from "./lut";
export interface Aids {
  cube?: Cube;
  amount: number;
  bypass: boolean;
  threshold: number;
  sensitivity: number;
  zoom: number;
  fx: number;
  fy: number;
}
// The server owns the source. Never composite guides into a capture.
export function render(
  video: HTMLImageElement,
  canvas: HTMLCanvasElement,
  chart: HTMLCanvasElement | undefined,
  tools: string[],
  rgb: boolean,
  mono: boolean,
  aids: Aids,
) {
  if (!video.naturalWidth) return;
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  const w = canvas.width,
    h = canvas.height;
  ctx.save();
  if (tools.includes("Mirror")) {
    ctx.translate(w, 0);
    ctx.scale(-1, 1);
  }
  const { zoom, fx, fy } = aids;
  const sw = video.naturalWidth / zoom,
    sh = video.naturalHeight / zoom;
  const sx = Math.max(
    0,
    Math.min(video.naturalWidth - sw, (video.naturalWidth * fx) / 100 - sw / 2),
  );
  const sy = Math.max(
    0,
    Math.min(
      video.naturalHeight - sh,
      (video.naturalHeight * fy) / 100 - sh / 2,
    ),
  );
  ctx.drawImage(video, sx, sy, sw, sh, 0, 0, w, h);
  ctx.restore();
  const zebra = tools.includes("Zebra"),
    peak = tools.includes("Peaking"),
    bw = tools.includes("B&W");
  const lut = aids.bypass ? undefined : aids.cube;
  const amount = aids.amount / 100,
    threshold = (255 * aids.threshold) / 100,
    edge = 90 - 8 * aids.sensitivity;
  if (!chart && !zebra && !peak && !bw && !lut) return;
  const frame = ctx.getImageData(0, 0, w, h);
  const p = frame.data,
    bins = Array.from({ length: rgb ? 3 : 1 }, () => new Uint32Array(128));
  for (let i = 0; i < p.length; i += 4) {
    const l = (54 * p[i] + 183 * p[i + 1] + 19 * p[i + 2]) >> 8;
    if (rgb) {
      for (let j = 0; j < 3; j++) bins[j][p[i + j] >> 1]++;
    } else bins[0][l >> 1]++;
    const sharp =
      peak &&
      i + 4 * w < p.length &&
      (i / 4) % w < w - 1 &&
      Math.max(Math.abs(p[i + 4] - p[i]), Math.abs(p[i + 4 * w] - p[i])) > edge;
    if (lut) grade(p, i, lut, amount);
    if (bw)
      p[i] =
        p[i + 1] =
        p[i + 2] =
          (54 * p[i] + 183 * p[i + 1] + 19 * p[i + 2]) >> 8;
    if (zebra && l >= threshold) {
      const pos = i / 4;
      p[i] =
        p[i + 1] =
        p[i + 2] =
          ((pos % w) + Math.floor(pos / w)) % 14 < 7 ? 255 : 0;
    } else if (sharp) {
      p[i] = mono ? 255 : 34;
      p[i + 1] = 255;
      p[i + 2] = mono ? 255 : 245;
    }
  }
  if (lut || zebra || bw || peak) ctx.putImageData(frame, 0, 0);
  if (!chart) return;
  const c = chart.getContext("2d")!;
  const width = chart.width,
    height = chart.height;
  c.clearRect(0, 0, width, height);
  const max = Math.sqrt(Math.max(...bins.map((b) => Math.max(...b)), 1));
  bins.forEach((b, j) => {
    c.beginPath();
    c.moveTo(0, height);
    b.forEach((n, x) =>
      c.lineTo(
        (x * width) / 127,
        height - 2 - ((height - 5) * Math.sqrt(n)) / max,
      ),
    );
    c.lineTo(width, height);
    c.closePath();
    c.fillStyle = rgb
      ? ["#ff6375", "#63eb9f", "#619bff"][j]
      : getComputedStyle(chart).color;
    c.globalAlpha = rgb ? 0.54 : 0.68;
    c.fill();
    c.strokeStyle = c.fillStyle;
    c.lineWidth = 2;
    c.stroke();
  });
}
