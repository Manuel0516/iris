export type Cube = {
  size: number;
  data: Float32Array;
  indices: Uint16Array[];
  weights: Float32Array[];
};
export function parseCube(text: string): Cube {
  let size = 0,
    min = [0, 0, 0],
    max = [1, 1, 1];
  const values: number[] = [];
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.split("#")[0].trim();
    if (!line || /^TITLE\s/.test(line)) continue;
    const words = line.split(/\s+/);
    if (words[0] === "LUT_3D_SIZE") {
      if (size || words.length !== 2) throw Error("Use one 3D cube");
      size = Number(words[1]);
      if (!Number.isInteger(size) || size < 2 || size > 65)
        throw Error("Use 2–65 points per axis");
    } else if (["DOMAIN_MIN", "DOMAIN_MAX"].includes(words[0])) {
      const domain = words.slice(1).map(Number);
      if (domain.length !== 3 || !domain.every(Number.isFinite))
        throw Error("Invalid LUT domain");
      if (words[0] === "DOMAIN_MIN") min = domain;
      else max = domain;
    } else {
      const v = words.map(Number);
      if (
        !size ||
        v.length !== 3 ||
        v.some((x) => !Number.isFinite(x) || Math.abs(x) > 1e6) ||
        values.length >= size ** 3 * 3
      )
        throw Error("Expected a 3D .cube file");
      values.push(...v);
    }
  }
  if (
    !size ||
    values.length !== size ** 3 * 3 ||
    min.some((x, i) => x >= max[i])
  )
    throw Error("Incomplete or invalid cube");
  const indices = [],
    weights = [];
  for (let c = 0; c < 3; c++) {
    const ix = new Uint16Array(256),
      frac = new Float32Array(256);
    for (let v = 0; v < 256; v++) {
      const x =
        Math.max(0, Math.min(1, (v / 255 - min[c]) / (max[c] - min[c]))) *
        (size - 1);
      ix[v] = Math.min(size - 2, Math.floor(x));
      frac[v] = x - ix[v];
    }
    indices.push(ix);
    weights.push(frac);
  }
  return {
    size,
    indices,
    weights,
    data: Float32Array.from(values, (x) => x * 255),
  };
}
const mix = (a: number, b: number, t: number) => a + (b - a) * t;
// .cube rows increment red first. Blend the eight corners in RGB order.
export function grade(
  p: Uint8ClampedArray,
  i: number,
  lut: Cube,
  amount: number,
) {
  const { data: d, indices, weights, size: n } = lut;
  const r = p[i],
    g = p[i + 1],
    b = p[i + 2];
  const x = weights[0][r],
    y = weights[1][g],
    z = weights[2][b];
  const row = n * 3,
    plane = n * row;
  const base = 3 * indices[0][r] + row * indices[1][g] + plane * indices[2][b];
  for (let c = 0; c < 3; c++) {
    const a = base + c,
      h = a + plane;
    const lo = mix(
      mix(d[a], d[a + 3], x),
      mix(d[a + row], d[a + row + 3], x),
      y,
    );
    const hi = mix(
      mix(d[h], d[h + 3], x),
      mix(d[h + row], d[h + row + 3], x),
      y,
    );
    p[i + c] = mix(p[i + c], mix(lo, hi, z), amount);
  }
}
