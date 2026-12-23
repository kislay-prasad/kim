/** The two Voice Mode designs: twin interlocked rings, and streams of rune particles. */

export const DESIGNS = {
  rings: {
    label: 'Twin rings',
    accent: '#2dffb2', second: '#ffd36b', bright: '#d8fff0',
    bg: '#02110f', text: '#eafff6', muted: '#7fbfa8',
  },
  script: {
    label: 'Ancient script',
    accent: '#ff9a2e', second: '#ffd36b', bright: '#fff0d0',
    bg: '#0d0604', text: '#fff1e0', muted: '#c4a287',
  },
} as const;
export type Design = keyof typeof DESIGNS;

// The humanoid is golden, so its screen is too.
export const paletteFor = (look: 'orb' | 'humanoid', design: Design) =>
  DESIGNS[look === 'humanoid' ? 'script' : design];

// 'knot' was the blue design this one replaced.
export const designOf = (saved: unknown): Design => (saved === 'script' || saved === 'knot' ? 'script' : 'rings');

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

/** The twin rings. */
export function coreLoops(t: number, level: number): Loop[] {
  const turn = 0.25 + t * 0.25;
  const loud = Math.max(0, Math.min(level, 1));
  const loops: Loop[] = [];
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

// ------------------------------------------------------------- ancient script
/** Elder Futhark, the oldest runic alphabet, for a to z. */
const FUTHARK = 'ᚨᛒᚲᛞᛖᚠᚷᚺᛁᛃᚲᛚᛗᚾᛟᛈᚲᚱᛊᛏᚢᚹᚹᛉᛃᛉ';

/** Spell text in runes; spaces and punctuation become the runic word divider. */
export function toRunes(text: string): string {
  return Array.from(text.toLowerCase().trim().replace(/[^\p{L}\p{M}\p{N}]+/gu, ' ').trim(), (ch) => {
    if (ch === ' ') return '᛫';
    const i = ch.charCodeAt(0) - 97;
    return FUTHARK[i >= 0 && i < 26 ? i : ch.charCodeAt(0) % 26];
  }).join('');
}

/** Words heard or answered, and how many seconds ago. */
export type Spoken = { text: string; who: 'you' | 'kim'; age: number };
export type Glyph = {
  char: string; who: 'you' | 'kim' | 'ring';
  x: number; y: number; angle: number; size: number; alpha: number; front: boolean;
};

const WORDS_LAST_S = 12;
const OUTER = Array.from(toRunes('kim hears the voice of the one who made me'));

export function scriptGlyphs(words: Spoken[], t: number, level: number): Glyph[] {
  const loud = Math.max(0, Math.min(level, 1));
  const glyphs: Glyph[] = [];
  // A carved ring around the streams, with a wave of light running round it.
  OUTER.forEach((char, i) => {
    const a = (i / OUTER.length) * TAU + t * 0.09;
    const wave = Math.max(0, Math.sin(a * 2 - t * 2.4));
    glyphs.push({
      char, who: 'ring', x: Math.cos(a) * 0.9, y: Math.sin(a) * 0.9, angle: a + Math.PI / 2,
      size: 0.07, alpha: Math.min(1, 0.28 + wave * 0.3 + loud * 0.5), front: false,
    });
  });
  // What was said circles on a tilted orbit, passing behind the stone and over it.
  for (const { text, who, age } of words) {
    if (age >= WORDS_LAST_S) continue;
    const runes = Array.from(toRunes(text)).slice(-36);
    const step = Math.min(0.2, 5.8 / runes.length);
    const tilt = who === 'you' ? -0.42 : 0.42;
    const head = t * 1.3 + (who === 'you' ? 0 : Math.PI);
    const fade = Math.min(1, (WORDS_LAST_S - age) / 3);
    runes.forEach((char, i) => {
      const a = head - i * step;
      const depth = Math.sin(a);
      const x = Math.cos(a) * 0.74;
      const y = depth * 0.3;
      glyphs.push({
        char, who,
        x: x * Math.cos(tilt) - y * Math.sin(tilt),
        y: x * Math.sin(tilt) + y * Math.cos(tilt),
        angle: tilt, size: 0.11 * (1 + depth * 0.3 + loud * 0.15),
        alpha: fade * (0.65 + depth * 0.35), front: depth > 0,
      });
    });
  }
  return glyphs;
}

/** A repeatable "random" number from 0 to 1. */
const rnd = (i: number) => {
  const x = Math.sin(i * 91.7) * 43758.5;
  return x - Math.floor(x);
};

const PARTICLES = 540;
const EMBERS = ['#fff0d0', '#ffd36b', '#ff9a2e', '#ff5a14'];

/** A spark, or a rune when `rune` is its number in the alphabet. */
export type Particle = { x: number; y: number; size: number; alpha: number; colour: number; rune: number | null };

/** Five ribbons of particles that weave round each other and never settle. */
export function runeStreams(t: number, level: number, lag = 0): Particle[] {
  const loud = Math.max(0, Math.min(level, 1));
  const time = t * 0.8 - lag;
  return Array.from({ length: PARTICLES }, (_, i) => {
    const stream = i % 5;
    const v = time * (stream % 2 ? 1 : -1) + rnd(i) * TAU;
    const wander = Math.sin(v * 3 + time * 2 + stream) * (14 + loud * 26) + (rnd(i + 3) - 0.5) * 14;
    const radius = 92 * (1 + loud * 0.14) + wander;
    const [x, y, z] = project3d(
      Math.cos(v) * radius,
      Math.sin(v * 2 + stream * 1.3) * 30 + (rnd(i + 4) - 0.5) * 12,
      Math.sin(v) * radius,
      stream * 0.63,
      time + stream * 1.26,
    );
    const near = 360 / (360 - z);
    const depth = Math.max(0, Math.min(1, (z + 110) / 220));
    const rune = i % 4 === 0;
    return {
      // 188 is the radius these numbers were drawn for.
      x: (x * near) / 188,
      y: (y * near) / 188,
      size: ((rune ? 9 + rnd(i) * 9 : 1.5 * (0.6 + rnd(i + 8))) * near * (1 + loud * 0.15)) / 188,
      alpha: Math.min(1, (0.12 + depth * 0.68) * (rune ? 1.2 : 1)),
      colour: i % 7 === 0 ? 0 : (i % 3) + 1,
      rune: rune ? (i / 4) % FUTHARK.length : null,
    };
  });
}

function project3d(x: number, y: number, z: number, tilt: number, turn: number): [number, number, number] {
  const y1 = y * Math.cos(tilt) - z * Math.sin(tilt);
  const z1 = y * Math.sin(tilt) + z * Math.cos(tilt);
  return [x * Math.cos(turn) + z1 * Math.sin(turn), y1, -x * Math.sin(turn) + z1 * Math.cos(turn)];
}

// Glowing runes are drawn once and then stamped: fast enough for hundreds.
const sprites = new Map<number, HTMLCanvasElement>();

function sprite(colour: number, rune: number): HTMLCanvasElement {
  const key = colour * 100 + rune;
  let canvas = sprites.get(key);
  if (!canvas) {
    canvas = document.createElement('canvas');
    canvas.width = canvas.height = 64;
    const g = canvas.getContext('2d')!;
    g.shadowColor = g.fillStyle = EMBERS[colour];
    g.shadowBlur = 7;
    g.font = '700 34px "Segoe UI Historic","Noto Sans Runic",serif';
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.fillText(FUTHARK[rune], 32, 32);
    sprites.set(key, canvas);
  }
  return canvas;
}

function drawStreams(g: CanvasRenderingContext2D, size: number, t: number, level: number): void {
  const c = size / 2;
  const heart = g.createRadialGradient(c, c, 0, c, c, size * (0.16 + level * 0.14));
  heart.addColorStop(0, `rgba(255,240,208,${0.15 + level * 0.3})`);
  heart.addColorStop(0.35, `rgba(255,140,30,${0.1 + level * 0.2})`);
  heart.addColorStop(1, 'rgba(255,60,0,0)');
  g.save();
  g.globalCompositeOperation = 'lighter';
  g.fillStyle = heart;
  g.fillRect(0, 0, size, size);
  // Three fading copies behind each particle make its tail.
  for (const lag of [0.135, 0.09, 0.045, 0]) {
    for (const p of runeStreams(t, level, lag)) {
      const x = c + p.x * c;
      const y = c + p.y * c;
      const s = p.size * c;
      if (!lag && p.rune !== null) {
        g.globalAlpha = p.alpha;
        g.drawImage(sprite(p.colour, p.rune), x - s, y - s, s * 2, s * 2);
        continue;
      }
      g.globalAlpha = lag ? p.alpha * 0.35 * (0.045 / lag) : p.alpha;
      g.fillStyle = EMBERS[p.colour];
      const dot = p.rune === null ? s : s * 0.14;
      g.fillRect(x - dot / 2, y - dot / 2, dot, dot);
    }
  }
  g.restore();
}

function drawScript(g: CanvasRenderingContext2D, size: number, t: number, level: number, words: Spoken[]): void {
  const c = size / 2;
  const colours = { ring: '#d9822b', you: '#ffe2a0', kim: '#ff7a2a' };
  const glyphs = scriptGlyphs(words, t, level);
  const write = (glyph: Glyph) => {
    g.save();
    g.translate(c + glyph.x * c, c + glyph.y * c);
    g.rotate(glyph.angle);
    g.globalAlpha = glyph.alpha;
    g.fillStyle = colours[glyph.who];
    if (glyph.who !== 'ring') {
      g.shadowColor = '#ff6a00';
      g.shadowBlur = size * 0.025;
    }
    g.font = `600 ${Math.round(glyph.size * c)}px "Segoe UI Historic","Noto Sans Runic",serif`;
    g.fillText(glyph.char, 0, 0);
    g.restore();
  };

  g.clearRect(0, 0, size, size);
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.strokeStyle = '#ff9a2e';
  g.lineWidth = Math.max(1, size / 600);
  for (const [radius, alpha] of [[0.98, 0.45], [0.82, 0.2]]) {
    g.globalAlpha = alpha;
    g.beginPath();
    g.arc(c, c, radius * c, 0, TAU);
    g.stroke();
  }
  g.globalAlpha = 1;
  glyphs.filter((glyph) => !glyph.front).forEach(write);
  drawStreams(g, size, t, level);
  glyphs.filter((glyph) => glyph.front).forEach(write);
}

/** Draw the chosen core with additive light, filling a square canvas. */
export function drawCore(
  g: CanvasRenderingContext2D,
  size: number,
  design: Design,
  t: number,
  level: number,
  words: Spoken[] = [],
): void {
  if (design === 'script') {
    drawScript(g, size, t, level, words);
    return;
  }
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
  glow(size * 0.36, second, '55');
  glow(size * (0.1 + level * 0.07), bright, 'ff');

  g.lineWidth = Math.max(0.7, size / 700);
  g.fillStyle = bright;
  for (const { second: other, points } of coreLoops(t, level)) {
    const depth = points[0][2];
    g.globalAlpha = Math.max(0.08, 0.28 + depth * 0.22);
    g.strokeStyle = other ? second : accent;
    g.beginPath();
    for (const [x, y] of points) g.lineTo(c + x * c, c + y * c);
    g.stroke();
    for (let j = 0; j < points.length - 1; j += 7) {
      g.fillRect(c + points[j][0] * c, c + points[j][1] * c, 1.4, 1.4);
    }
  }
  g.globalAlpha = 1;
  g.globalCompositeOperation = 'source-over';
}
