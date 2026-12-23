/** "Lava heart": a black rock K with glowing cracks that breaks apart and closes. */

type Point = [number, number];
type Line = { from: Point; to: Point; width: number };

const TAU = Math.PI * 2;
const K: Point[] = [[-44, -60], [-18, -60], [-18, -14], [22, -60], [56, -60], [8, -3], [58, 60], [24, 60], [-18, 9], [-18, 60], [-44, 60]];

/** Repeatable "random" number for a seed. */
const rnd = (i: number) => {
  const x = Math.sin(i * 91.7) * 43758.5;
  return x - Math.floor(x);
};

/** How far the rock is open (0 to 1) at `u`, a position in one loop. */
export const openAt = (u: number) => Math.max(0, Math.sin(u * TAU)) ** 1.6;

/** Eight triangles that break the letter apart. */
export const SHARDS: Point[][] = (() => {
  const n = 2;
  const corner = (i: number, j: number): Point => [
    -60 + (i * 120) / n + (i > 0 && i < n ? (rnd(11 + i * 7 + j * 13) - 0.5) * 26 : 0),
    -66 + (j * 132) / n + (j > 0 && j < n ? (rnd(11 + i * 11 + j * 3) - 0.5) * 26 : 0),
  ];
  const out: Point[][] = [];
  for (let j = 0; j < n; j++) {
    for (let i = 0; i < n; i++) {
      const [a, b, c, d] = [corner(i, j), corner(i + 1, j), corner(i, j + 1), corner(i + 1, j + 1)];
      if (rnd(11 + i + j * 9) > 0.5) out.push([a, b, d], [a, d, c]);
      else out.push([a, b, c], [b, d, c]);
    }
  }
  return out;
})();

export function crackLines(): Line[] {
  const lines: Line[] = [];
  const branch = (x: number, y: number, angle: number, length: number, width: number, depth: number, seed: number) => {
    if (depth > 4) return;
    const to: Point = [x + Math.cos(angle) * length, y + Math.sin(angle) * length];
    lines.push({ from: [x, y], to, width });
    branch(...to, angle + (rnd(seed) - 0.5) * 1.3, length * 0.9, width * 0.75, depth + 1, seed * 2 + 1);
    if (rnd(seed + 3) > 0.45) {
      const side = rnd(seed + 4) > 0.5 ? 1.2 : -1.2;
      branch(...to, angle + side, length * 0.7, width * 0.6, depth + 2, seed * 2 + 2);
    }
  };
  [[-31, 60, -1.57], [-31, -60, 1.57], [44, -60, 2.35], [42, 60, -2.3], [-18, 4, -0.6]].forEach(
    ([x, y, a], i) => branch(x, y, a, 17, 3.6, 0, i * 19 + 3),
  );
  return lines;
}

const CRACKS = crackLines();

// ------------------------------------------------------------------ drawing
let texture: HTMLCanvasElement | null = null;

/** Black basalt, lit from the top left. Made once. */
function rock(): HTMLCanvasElement | null {
  if (texture) return texture;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 170;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;
  const noise = (x: number, y: number, seed: number) => {
    const xi = Math.floor(x);
    const yi = Math.floor(y);
    const ease = (t: number) => t * t * (3 - 2 * t);
    const u = ease(x - xi);
    const v = ease(y - yi);
    const at = (a: number, b: number) => rnd(a * 57 + b * 131 + seed);
    return (at(xi, yi) * (1 - u) + at(xi + 1, yi) * u) * (1 - v) + (at(xi, yi + 1) * (1 - u) + at(xi + 1, yi + 1) * u) * v;
  };
  const height = (a: number, b: number) =>
    noise(a / 34, b / 34, 34) * 0.55 + noise(a / 11, b / 11, 39) * 0.3 + noise(a / 3, b / 3, 43) * 0.15;
  const dark = [18, 13, 13];
  const light = [87, 71, 74];
  const image = ctx.createImageData(170, 170);
  for (let y = 0; y < 170; y++) {
    for (let x = 0; x < 170; x++) {
      const h = height(x, y);
      const lit = (h - height(x - 2, y - 2)) * 5;
      const t = Math.max(0, Math.min(1, (h - 0.25) * 1.8));
      const i = (y * 170 + x) * 4;
      for (let k = 0; k < 3; k++) image.data[i + k] = (dark[k] + (light[k] - dark[k]) * t) * (1 + lit);
      image.data[i + 3] = 255;
    }
  }
  ctx.putImageData(image, 0, 0);
  texture = canvas;
  return texture;
}

function path(g: CanvasRenderingContext2D, points: Point[]) {
  g.beginPath();
  points.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
  g.closePath();
}

/** Draw one frame into a square canvas of `size` device pixels. */
export function drawLava(g: CanvasRenderingContext2D, size: number, u: number, runes = true): void {
  // Without the rune ring the letter can fill more of the square (app icons).
  const scale = size / (runes ? 250 : 160);
  const glow = (colour: string, blur: number) => {
    g.shadowColor = colour;
    g.shadowBlur = blur * scale;
  };
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, size, size);
  g.setTransform(scale, 0, 0, scale, size / 2, size / 2);

  const halo = g.createRadialGradient(0, 0, 0, 0, 0, runes ? 124 : 80);
  halo.addColorStop(0, '#521505');
  halo.addColorStop(1, '#52150500');
  g.fillStyle = halo;
  g.fillRect(-125, -125, 250, 250);

  // Runes on a tilted ring: the far half behind the letter, the near half over it.
  const ring = (front: boolean) => {
    if (!runes) return;
    g.strokeStyle = '#ff8a3d';
    g.lineWidth = 3.4;
    g.lineCap = 'round';
    glow('#ff8a3d', 10);
    for (let i = 0; i < 14; i++) {
      const a = (i / 14 + (u * 2) / 14) * TAU;
      const z = Math.sin(a);
      if (z > 0 !== front) continue;
      const s = 10;
      const seed = (i % 14) * 7;
      g.save();
      g.translate(Math.cos(a) * 108, 26 + z * 36);
      g.scale(1 + z * 0.3, 1 + z * 0.3);
      g.globalAlpha = 0.4 + 0.3 * (z + 1);
      g.beginPath();
      g.moveTo(0, -s);
      g.lineTo(0, s);
      g.moveTo(0, -s + rnd(seed) * s);
      g.lineTo((rnd(seed + 1) > 0.5 ? 0.7 : -0.7) * s, rnd(seed + 2) * s - s * 0.3);
      g.moveTo(0, rnd(seed + 3) * s);
      g.lineTo((rnd(seed + 4) > 0.5 ? 0.6 : -0.6) * s, rnd(seed + 5) * s);
      g.stroke();
      g.restore();
    }
    g.globalAlpha = 1;
    g.shadowBlur = 0;
  };

  const open = openAt(u);
  const pulse = 0.55 + 0.45 * Math.sin(u * TAU * 2);
  ring(false);

  g.save();
  g.translate(0, Math.sin(u * TAU) * 4);
  // The molten heart seen through the gaps.
  g.fillStyle = '#ff6a1a';
  glow('#ff3d00', 18 + open * 30);
  g.save();
  g.scale(0.94, 0.94);
  path(g, K);
  g.fill();
  g.restore();
  g.shadowBlur = 0;

  const stone = rock();
  SHARDS.forEach((shard, i) => {
    const cx = (shard[0][0] + shard[1][0] + shard[2][0]) / 3;
    const cy = (shard[0][1] + shard[1][1] + shard[2][1]) / 3;
    g.save();
    g.translate(cx + cx * 0.14 * open, cy + cy * 0.14 * open);
    g.rotate((rnd(i) - 0.5) * open * 0.17);
    g.translate(-cx, -cy);
    // Thickness, then the face.
    for (let d = 11; d > 0; d -= 1.5) {
      g.save();
      g.translate(d * 0.55, d);
      path(g, shard);
      g.clip();
      path(g, K);
      g.fillStyle = '#1a0b08';
      g.fill();
      g.restore();
    }
    path(g, shard);
    g.clip();
    path(g, K);
    g.save();
    g.clip();
    if (stone) g.drawImage(stone, -85, -85);
    g.restore();
    g.strokeStyle = '#ff7a2a66';
    g.lineWidth = 2.4;
    path(g, K);
    g.stroke();
    g.restore();
  });

  g.save();
  path(g, K);
  g.clip();
  g.strokeStyle = '#ffb02e';
  g.lineCap = 'round';
  g.globalAlpha = 0.55 + 0.45 * pulse;
  glow('#ff4a00', 12);
  for (const { from, to, width } of CRACKS) {
    g.lineWidth = width;
    g.beginPath();
    g.moveTo(...from);
    g.lineTo(...to);
    g.stroke();
  }
  g.restore();
  g.restore();

  // Embers.
  g.fillStyle = '#ff7a1f';
  for (let i = 0; runes && i < 22; i++) {
    const v = (u * (1 + (i % 2)) + rnd(i)) % 1;
    g.globalAlpha = (1 - v) * 0.9;
    g.fillRect((rnd(i + 40) - 0.5) * 170 + Math.sin(v * 6 + i) * 8, 80 - v * 180, 3, 3);
  }
  g.globalAlpha = 1;
  ring(true);
}
