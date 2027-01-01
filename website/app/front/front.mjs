// Shared by the drawing pad on the front page and the small files that are made for it at every build.
export const MEMORY = 'petroglyf.front.v1'; // where the browser remembers whether the pad is open
export const CLOSEST = 200; // how many of the closest drawings light up on the map
export const SHOWN = 8; // how many of them are shown as figures
export const FIELD = [300, 220]; // the field that the example drawings are made in
const LINE = .034; // width of a line, as a share of the longest side of the drawing

// The drawing as the 64 by 64 picture that the library compares: centred, and with equally thin lines whatever its size.
export function maskOf(strokes) {
  const points = strokes.flat(), xs = points.map(p => p[0]), ys = points.map(p => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const line = Math.max(x1 - x0, y1 - y0, 1) * LINE, inkW = x1 - x0 + line, inkH = y1 - y0 + line;
  const scale = 64 * .8 / Math.max(inkW, inkH), reach = line * scale / 2 + .5;
  const X = x => 32 + (x - (x0 + x1) / 2) * scale, Y = y => 32 + (y - (y0 + y1) / 2) * scale;
  const alpha64 = new Uint8Array(4096);
  for (const stroke of strokes) for (let i = 0; i < Math.max(1, stroke.length - 1); i++) {
    const [a, b] = [stroke[i], stroke[i + 1] || stroke[i]], ax = X(a[0]), ay = Y(a[1]), dx = X(b[0]) - ax, dy = Y(b[1]) - ay, length2 = dx * dx + dy * dy || 1;
    for (let y = Math.max(0, Math.floor(Math.min(ay, ay + dy) - reach)); y < Math.min(64, Math.max(ay, ay + dy) + reach); y++)
      for (let x = Math.max(0, Math.floor(Math.min(ax, ax + dx) - reach)); x < Math.min(64, Math.max(ax, ax + dx) + reach); x++) {
        const px = x + .5 - ax, py = y + .5 - ay, t = Math.max(0, Math.min(1, (px * dx + py * dy) / length2));
        const ink = Math.round(255 * Math.max(0, Math.min(1, reach - Math.hypot(px - t * dx, py - t * dy))));
        if (ink > alpha64[y * 64 + x]) alpha64[y * 64 + x] = ink;
      }
  }
  return {alpha64, inkW, inkH};
}

// The first n points of a drawing, as it stands while the hand is still moving.
export function cut(strokes, n) {
  const out = [];
  for (const stroke of strokes) {
    if (n <= 0) break;
    out.push(stroke.slice(0, n));
    n -= stroke.length;
  }
  return out;
}
