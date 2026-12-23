/** The two Voice Mode designs: twin interlocked rings, and runes around a molten stone. */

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
const INNER = Array.from(toRunes('speak and it shall be done'));

export function scriptGlyphs(words: Spoken[], t: number, level: number): Glyph[] {
  const loud = Math.max(0, Math.min(level, 1));
  const glyphs: Glyph[] = [];
  // Two carved rings turning against each other.
  for (const [runes, radius, speed, size] of [[OUTER, 0.88, 0.09, 0.075], [INNER, 0.6, -0.16, 0.062]] as const) {
    runes.forEach((char, i) => {
      const a = (i / runes.length) * TAU + t * speed;
      // A wave of light runs round the ring.
      const wave = Math.max(0, Math.sin(a * 2 - t * 2.4));
      glyphs.push({
        char, who: 'ring', x: Math.cos(a) * radius, y: Math.sin(a) * radius, angle: a + Math.PI / 2,
        size, alpha: Math.min(1, 0.28 + wave * 0.3 + loud * 0.5), front: false,
      });
    });
  }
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

function drawStone(g: CanvasRenderingContext2D, size: number, t: number, level: number): void {
  const c = size / 2;
  const radius = size * (0.17 + level * 0.025);
  const shade = g.createRadialGradient(c - radius / 3, c - radius / 3, 0, c, c, radius);
  shade.addColorStop(0, '#57474a');
  shade.addColorStop(1, '#120d0d');
  g.save();
  g.shadowColor = '#ff3d00';
  g.shadowBlur = size * (0.07 + level * 0.12);
  g.fillStyle = shade;
  g.beginPath();
  g.arc(c, c, radius, 0, TAU);
  g.fill();
  g.clip();
  // Cracks from the molten heart, brighter with the voice.
  g.strokeStyle = '#ffb02e';
  g.lineCap = 'round';
  g.shadowBlur = size * 0.02;
  g.globalAlpha = 0.6 + 0.25 * Math.sin(t * 2.2) + level * 0.15;
  for (let i = 0; i < 7; i++) {
    let x = c;
    let y = c;
    for (let j = 1; j <= 5; j++) {
      const a = (i / 7) * TAU + Math.sin(i * 5.3 + j * 2.1) * 0.45;
      g.lineWidth = Math.max(1, size * 0.011 * (1 - j / 6));
      g.beginPath();
      g.moveTo(x, y);
      x = c + Math.cos(a) * radius * (j / 4.6);
      y = c + Math.sin(a) * radius * (j / 4.6);
      g.lineTo(x, y);
      g.stroke();
    }
  }
  const heart = g.createRadialGradient(c, c, 0, c, c, radius * (0.45 + level * 0.4));
  heart.addColorStop(0, '#fff0d0ff');
  heart.addColorStop(0.4, '#ff9a2eaa');
  heart.addColorStop(1, '#ff3d0000');
  g.globalAlpha = 1;
  g.shadowBlur = 0;
  g.fillStyle = heart;
  g.fillRect(c - radius, c - radius, radius * 2, radius * 2);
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
  for (const [radius, alpha] of [[0.96, 0.5], [0.8, 0.3], [0.53, 0.3]]) {
    g.globalAlpha = alpha;
    g.beginPath();
    g.arc(c, c, radius * c, 0, TAU);
    g.stroke();
  }
  g.globalAlpha = 1;
  glyphs.filter((glyph) => !glyph.front).forEach(write);
  drawStone(g, size, t, level);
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
