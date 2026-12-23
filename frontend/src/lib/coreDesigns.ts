/** The two Voice Mode designs: twin interlocked rings and an energy knot. */

export const DESIGNS = {
  rings: {
    label: 'Twin rings',
    accent: '#2dffb2', second: '#ffd36b', bright: '#d8fff0',
    bg: '#02110f', text: '#eafff6', muted: '#7fbfa8',
  },
  knot: {
    label: 'Energy knot',
    accent: '#38d6ff', second: '#8c7bff', bright: '#e4f8ff',
    bg: '#020a16', text: '#e8f8ff', muted: '#86b4cc',
  },
} as const;
export type Design = keyof typeof DESIGNS;

export const designOf = (saved: unknown): Design => (saved === 'knot' ? 'knot' : 'rings');

type Point = [x: number, y: number, depth: number];
/** A closed line. Coordinates are fractions of the circle it is drawn in. */
export type Loop = { second: boolean; points: Point[] };

const TAU = Math.PI * 2;

/** Tip towards the viewer, turn around the upright axis, then add perspective. */
function project(x: number, y: number, z: number, tilt: number, turn: number): Point {
  const y1 = y * Math.cos(tilt) - z * Math.sin(tilt);
  const z1 = y * Math.sin(tilt) + z * Math.cos(tilt);
  const x2 = x * Math.cos(turn) + z1 * Math.sin(turn);
  const z2 = -x * Math.sin(turn) + z1 * Math.cos(turn);
  const f = 3.5 / (3.5 - z2);
  return [x2 * f, y1 * f, z2];
}

const loop = (segments: number, second: boolean, at: (v: number) => Point): Loop => ({
  second,
  points: Array.from({ length: segments + 1 }, (_, j) => at((j / segments) * TAU)),
});

export function coreLoops(design: Design, t: number, level: number): Loop[] {
  const turn = 0.25 + t * 0.25;
  const loud = Math.max(0, Math.min(level, 1));
  const loops: Loop[] = [];
  if (design === 'rings') {
    const tube = 0.11 + loud * 0.05;
    for (const second of [false, true]) {
      for (let i = 0; i < 64; i++) {
        const u = (i / 64) * TAU + t * (second ? -0.12 : 0.12);
        loops.push(loop(28, second, (v) => {
          const r = 0.6 + tube * Math.cos(v);
          const x = r * Math.cos(u);
          const y = tube * Math.sin(v);
          const z = r * Math.sin(u);
          // The second ring passes through the first at a right angle.
          return second ? project(x, -z, y, 1.0, turn) : project(x, y, z, 1.0, turn);
        }));
      }
    }
    return loops;
  }
  const thick = 0.085 + loud * 0.035;
  for (let i = 0; i < 40; i++) {
    const around = (i / 40) * TAU + t * 0.6;
    loops.push(loop(150, i % 8 < 2, (v) => {
      const r = 0.43 + 0.18 * Math.cos(3 * v) + thick * Math.cos(around + 4 * v);
      return project(
        r * Math.cos(2 * v),
        r * Math.sin(2 * v),
        0.25 * Math.sin(3 * v) + thick * Math.sin(around + 4 * v),
        0.45,
        turn,
      );
    }));
  }
  return loops;
}

/** Draw the chosen core with additive light, filling a square canvas. */
export function drawCore(
  g: CanvasRenderingContext2D,
  size: number,
  design: Design,
  t: number,
  level: number,
): void {
  const { accent, second, bright } = DESIGNS[design];
  const c = size / 2;
  g.clearRect(0, 0, size, size);
  g.globalCompositeOperation = 'lighter';

  const glow = (radius: number, colour: string, alpha: string) => {
    const fill = g.createRadialGradient(c, c, 0, c, c, radius);
    fill.addColorStop(0, colour + alpha);
    fill.addColorStop(1, colour + '00');
    g.globalAlpha = 1;
    g.fillStyle = fill;
    g.fillRect(0, 0, size, size);
  };
  glow(size * 0.36, design === 'rings' ? second : accent, '55');
  glow(size * (0.1 + level * 0.07), bright, 'ff');

  g.lineWidth = Math.max(0.7, size / 700);
  g.fillStyle = bright;
  for (const { second: other, points } of coreLoops(design, t, level)) {
    const depth = points[0][2];
    g.globalAlpha = Math.max(0.08, 0.28 + depth * 0.22);
    g.strokeStyle = other ? second : accent;
    g.beginPath();
    for (const [x, y] of points) g.lineTo(c + x * c, c + y * c);
    g.stroke();
    if (design === 'rings') {
      for (let j = 0; j < points.length - 1; j += 7) {
        g.fillRect(c + points[j][0] * c, c + points[j][1] * c, 1.4, 1.4);
      }
    }
  }
  g.globalAlpha = 1;
  g.globalCompositeOperation = 'source-over';
}
