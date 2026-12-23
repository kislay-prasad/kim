/** KIM's humanoid: a half body of moving runes and sparks, rune eyes and a
 * mouth of letters, its hands around an orb. Original artwork drawn on a canvas. */

export const FIGURE = { width: 520, height: 560 };
export type FigurePose = { state: string; open: number };
type Point = [number, number];
type Capsule = [from: Point, to: Point, r1: number, r2: number];

const TAU = Math.PI * 2;
const LOOP = 7; // seconds; every motion is expressed in turns of this loop
const RUNES = 'ᚠᚢᚦᚨᚱᚲᚷᚹᚺᚾᛁᛃᛇᛈᛉᛊᛏᛒᛖᛗᛚᛜᛞᛟ';
const COLOURS = ['#fff0d0', '#ffd36b', '#ff9a2e', '#ff5a14'];
const FONT = '"Segoe UI Historic","Noto Sans Runic",serif';
// Head outline: half width at height v (-1 crown .. 1 chin).
const OUTLINE: Point[] = [[-1, 0], [-0.93, 0.42], [-0.78, 0.66], [-0.5, 0.79], [-0.15, 0.8], [0.1, 0.76],
  [0.35, 0.68], [0.6, 0.53], [0.82, 0.36], [0.95, 0.2], [1, 0]];
const HEAD_W = 150, HEAD_H = 185, EYE_Y = -30, EYE_X = 52, MOUTH_Y = 86;

const rnd = (i: number) => {
  const x = Math.sin(i * 91.7) * 43758.5;
  return x - Math.floor(x);
};

function halfWidth(v: number): number {
  for (let i = 1; i < OUTLINE.length; i++) {
    if (v <= OUTLINE[i][0]) {
      const [a, b] = OUTLINE[i - 1], [c, d] = OUTLINE[i];
      return b + (d - b) * (v - a) / (c - a);
    }
  }
  return 0;
}

/** How far the mouth opens for each playback pose. */
export const mouthOpen = (mouth: string | undefined): number =>
  ({ narrow: 0.3, round: 0.6, open: 1 } as Record<string, number>)[mouth ?? ''] ?? 0;

/** 1 is open; a short blink comes once in every loop. `t` is in seconds. */
export function blinkAt(t: number): number {
  const u = (t / LOOP) % 1;
  return u > 0.62 && u < 0.67 ? 0.08 : 1;
}

/** The letters that make up the mouth: a flat line at rest, a wave when speaking. */
export function mouthRunes(open: number, t: number) {
  const u = t / LOOP;
  return Array.from({ length: 23 }, (_, i) => {
    const q = (i - 11) / 11, env = 1 - q * q;
    return {
      x: q * 66,
      y: open ? MOUTH_Y + Math.sin(i * 1.7 - u * TAU * 12) * open * 24 * env : MOUTH_Y,
      size: 10 + env * 8,
      alpha: 0.35 + env * 0.65,
      glyph: i + Math.floor(u * 30),
    };
  });
}

export function drawKim(g: CanvasRenderingContext2D, t: number, pose: FigurePose): void {
  const u = t / LOOP;
  const m = pose.open;
  const speaking = pose.state === 'speaking', thinking = pose.state === 'thinking';
  const breath = Math.sin(u * TAU) * 3;

  const glow = (x: number, y: number, r: number, a: number, rgb = '255,140,30') => {
    const q = g.createRadialGradient(x, y, 0, x, y, r);
    q.addColorStop(0, `rgba(${rgb},${Math.min(1, a)})`);
    q.addColorStop(1, `rgba(${rgb},0)`);
    g.fillStyle = q;
    g.fillRect(x - r, y - r, r * 2, r * 2);
  };
  const dot = (x: number, y: number, size: number, a: number, colour: number) => {
    g.globalAlpha = Math.max(0, Math.min(1, a));
    g.fillStyle = COLOURS[colour];
    g.fillRect(x - size / 2, y - size / 2, size, size);
  };
  const rune = (x: number, y: number, size: number, a: number, i: number, colour: number, turn = 0) => {
    g.save();
    g.translate(x, y);
    if (turn) g.rotate(turn);
    g.globalAlpha = Math.max(0, Math.min(1, a));
    g.fillStyle = COLOURS[colour];
    g.font = `700 ${Math.round(size)}px ${FONT}`;
    g.fillText(RUNES[i % RUNES.length], 0, 0);
    g.restore();
  };

  // Runes and sparks over a limb, brightest at its edges so the shape reads.
  const flow = ([a, b, r1, r2]: Capsule, seed: number) => {
    const dx = b[0] - a[0], dy = b[1] - a[1], len = Math.hypot(dx, dy) || 1;
    const nx = -dy / len, ny = dx / len;
    const count = Math.round((len + r1) * (r1 + r2) / 14);
    for (let i = 0; i < count; i++) {
      const k = seed + i, p = (rnd(k) + u * 0.7) % 1, v = rnd(k + 0.5) * 2 - 1;
      const side = Math.sign(v) * Math.abs(v) ** 0.45;
      const r = (r1 + (r2 - r1) * p + Math.sin(p * Math.PI) * r1 * 0.12) * 0.92;
      const x = a[0] + dx * p + nx * side * r + Math.sin(u * TAU * 3 + k) * 1.2;
      const y = a[1] + dy * p + ny * side * r + Math.cos(u * TAU * 2 + k) * 1.2;
      const alpha = 0.12 + Math.abs(side) ** 5 * 0.85, colour = k % 7 === 0 ? 0 : 1 + (k % 3);
      if (i % 11 === 0) rune(x, y, 9 + rnd(k + 2) * 6, alpha + 0.15, k, colour);
      else dot(x, y, 2.8, alpha, colour);
    }
  };

  const capsule = ([a, b, r1, r2]: Capsule, grow: number) => {
    const turn = Math.atan2(b[1] - a[1], b[0] - a[0]);
    g.beginPath();
    g.arc(a[0], a[1], r1 + grow, turn + Math.PI / 2, turn - Math.PI / 2);
    g.arc(b[0], b[1], r2 + grow, turn - Math.PI / 2, turn + Math.PI / 2);
    g.closePath();
    g.fill();
  };

  // A solid limb: one glowing outline round the whole part, dark inside.
  const part = (parts: Capsule[], seed: number) => {
    g.globalCompositeOperation = 'source-over';
    g.globalAlpha = 1;
    g.shadowColor = '#ff8a1e';
    g.shadowBlur = 16;
    g.fillStyle = '#ffb347';
    for (const c of parts) capsule(c, 3);
    g.shadowBlur = 0;
    g.fillStyle = '#2a1307';
    for (const c of parts) capsule(c, 0);
    g.globalCompositeOperation = 'lighter';
    parts.forEach((c, k) => flow(c, seed + k * 977));
    g.globalAlpha = 1;
    g.globalCompositeOperation = 'source-over';
  };

  // Palm, four jointed fingers and a thumb.
  const hand = (wrist: Point, dir: number, z: number, spread: number, thumb: number, curl: number): Capsule[] => {
    const at = (o: Point, angle: number, len: number): Point => [o[0] + Math.cos(angle) * len, o[1] + Math.sin(angle) * len];
    const middle = at(wrist, dir, 30 * z);
    const parts: Capsule[] = [[wrist, middle, 19 * z, 23 * z]];
    [-1.5, -0.5, 0.5, 1.5].forEach((f, i) => {
      const root = at(middle, dir + Math.PI / 2, f * 11.5 * z), angle = dir + f * spread;
      const len = [26, 31, 30, 23][i] * z, knuckle = at(root, angle, len);
      const tip = at(knuckle, angle - thumb * curl, len * 0.8);
      parts.push([root, knuckle, 8.2 * z, 7 * z], [knuckle, tip, 7 * z, 5.6 * z]);
    });
    const root = at(wrist, dir + thumb * 1.15, 17 * z), mid = at(root, dir + thumb * (0.62 + spread * 2), 26 * z);
    const tip = at(mid, dir + thumb * 0.22, 20 * z);
    parts.push([wrist, root, 15 * z, 12 * z], [root, mid, 11 * z, 8.5 * z], [mid, tip, 8.5 * z, 6 * z]);
    return parts;
  };

  const torso = () => {
    const w = 96, top = 260;
    const path = () => {
      g.beginPath();
      g.moveTo(-27, top - 30);
      g.quadraticCurveTo(-34, top + 14, -w, top + 38 + breath);
      g.quadraticCurveTo(-w * 0.96, top + 120, -w * 0.62, top + 240);
      g.lineTo(-w * 0.66, top + 330);
      g.lineTo(w * 0.66, top + 330);
      g.lineTo(w * 0.62, top + 240);
      g.quadraticCurveTo(w * 0.96, top + 120, w, top + 38 + breath);
      g.quadraticCurveTo(34, top + 14, 27, top - 30);
      g.closePath();
    };
    g.globalCompositeOperation = 'source-over';
    g.globalAlpha = 1;
    g.shadowColor = '#ff8a1e';
    g.shadowBlur = 18;
    g.strokeStyle = '#ffb347';
    g.lineWidth = 5;
    path();
    g.stroke();
    g.shadowBlur = 0;
    g.fillStyle = '#221006';
    path();
    g.fill();
    g.save();
    path();
    g.clip();
    g.globalCompositeOperation = 'lighter';
    for (let i = 0; i < 1600; i++) {
      const x = (rnd(i) * 2 - 1) * w, y = top - 30 + ((rnd(i + 1) + u * 0.6) % 1) * 360;
      const rim = Math.abs(x) / w;
      if (i % 11 === 0) rune(x, y, 9 + rnd(i + 2) * 7, 0.2 + rim ** 3, i, 1 + (i % 3));
      else dot(x, y, 2.6, 0.1 + rim ** 4 * 0.8, i % 7 === 0 ? 0 : 1 + (i % 3));
    }
    g.restore();
  };

  const orb = () => {
    const y = 392 + Math.sin(u * TAU * 2) * 10;
    const power = speaking ? 1 + m * 0.4 : pose.state === 'listening' ? 1.15 : thinking ? 1.05 : 0.85;
    const spin = u * TAU * (thinking ? 3 : 1);
    g.globalCompositeOperation = 'lighter';
    g.globalAlpha = 1;
    glow(0, y, 90 * power, 0.85 * power, '255,170,50');
    glow(0, y, 30 * power, 1, '255,245,215');
    for (let k = 0; k < 2; k++) {
      for (let i = 0; i < 14; i++) {
        const a = i / 14 * TAU + (k ? -spin : spin), r = 44 + k * 20;
        rune(Math.cos(a) * r, y + Math.sin(a) * r * (k ? 0.45 : 0.8), 13, 0.5 + 0.5 * Math.sin(a) ** 2, i + k * 7, k);
      }
    }
    g.globalAlpha = 1;
    g.globalCompositeOperation = 'source-over';
  };

  const shoulder = (side: number) => {
    g.save();
    g.translate(side * 122, 318 + breath);
    g.scale(1.3, 1.3);
    g.globalCompositeOperation = 'lighter';
    for (let i = 0; i < 260; i++) {
      const a = rnd(i + side * 3) * TAU + u * TAU * (i % 2 ? 0.5 : -0.5), q = Math.sqrt(rnd(i + 1));
      const x = Math.cos(a) * q * 42, y = Math.sin(a) * q * 42;
      if (i % 12 === 0) rune(x, y, 10, 0.25 + q * q * 0.7, i, 1 + (i % 3));
      else dot(x, y, 2.5, 0.12 + q ** 4 * 0.85, i % 7 === 0 ? 0 : 1 + (i % 3));
    }
    g.globalAlpha = 1;
    glow(0, 0, 60, 0.3);
    g.restore();
  };

  const head = () => {
    const yaw = Math.sin(u * TAU) * 0.22, dx = Math.sin(yaw) * HEAD_W * 0.8;
    g.globalCompositeOperation = 'source-over';
    g.globalAlpha = 1;
    glow(0, 0, 230, 0.1);
    g.globalCompositeOperation = 'lighter';
    for (let i = 0; i < 3400; i++) {
      const v = rnd(i) * 2 - 1, th = rnd(i + 1) * TAU, w = halfWidth(v) * HEAD_W;
      let x = Math.sin(th) * w, z = Math.cos(th) * w * 0.9;
      let y = v * HEAD_H + Math.sin(u * TAU * 2 + i) * 2.5;
      if (z > 0 && y > MOUTH_Y + 8) y += m * 16 * Math.min(1, (y - MOUTH_Y - 8) / 40);
      const turned = x * Math.cos(yaw) + z * Math.sin(yaw);
      z = -x * Math.sin(yaw) + z * Math.cos(yaw);
      x = turned;
      const rim = Math.abs(x) / Math.max(1, halfWidth(v) * HEAD_W);
      // Keep the eye sockets and the mouth clear of sparks.
      let hole = Math.min(1, Math.max(0, Math.hypot((Math.abs(x - dx) - EYE_X) / 46, (y - EYE_Y) / 30) - 0.55) * 1.8);
      hole *= Math.min(1, Math.max(0, Math.hypot((x - dx) / 64, (y - MOUTH_Y) / (22 + m * 16)) - 0.55) * 1.8);
      const alpha = (0.09 + Math.max(0, z / HEAD_W) * 0.25 + rim ** 4 * 0.6) * (z > 0 ? hole : 1);
      const colour = i % 7 === 0 ? 0 : 1 + (i % 3);
      if (i % 8 === 0) rune(x, y, 11 + rnd(i + 5) * 8, alpha, i, colour);
      else dot(x, y, 3, alpha, colour);
    }
    // Brows, nose and cheekbones shaped by light.
    for (const side of [-1, 1]) {
      for (let i = 0; i < 70; i++) {
        const p = (rnd(i + side * 9) + u) % 1;
        dot(dx + side * (24 + p * 58), EYE_Y - 25 - (thinking ? 6 : 0) - Math.sin(p * Math.PI * 0.85) * 9 + (rnd(i) - 0.5) * 4,
          1.9, 0.25 + Math.sin(p * Math.PI) * 0.6, 1 + (i % 2));
      }
    }
    for (let i = 0; i < 110; i++) {
      const p = rnd(i), side = i % 2 ? 1 : -1;
      if (i < 50) dot(dx + side * (5 + p * p * 9), EYE_Y + 2 + p * 50, 1.6, 0.12 + p * 0.35, 1);
      else dot(dx + side * (44 + p * 40), EYE_Y + 46 - p * 24 + (rnd(i + 1) - 0.5) * 6, 1.7, 0.15 + Math.sin(p * Math.PI) * 0.4, 2);
    }
    g.globalAlpha = 1;
    g.globalCompositeOperation = 'source-over';
    eye(dx - EYE_X, -1);
    eye(dx + EYE_X, 1);
    g.globalCompositeOperation = 'lighter';
    for (const r of mouthRunes(m, t)) rune(dx + r.x, r.y, r.size, r.alpha, r.glyph, r.glyph % 3 ? 1 : 0);
    g.globalAlpha = 1;
    glow(dx, MOUTH_Y, 60, 0.12 + m * 0.3, '255,190,80');
  };

  // An almond eye with a ring of turning runes for an iris.
  const eye = (x: number, side: number) => {
    const open = blinkAt(t), w = 23, up = 13 * open + 0.5, low = 9 * open + 0.3;
    const lids = () => {
      g.beginPath();
      g.moveTo(-w, 1.5);
      g.bezierCurveTo(-w * 0.55, -up, w * 0.35, -up * 1.12, w, -2.5);
      g.bezierCurveTo(w * 0.5, low, -w * 0.4, low * 1.15, -w, 1.5);
      g.closePath();
    };
    g.save();
    g.translate(x, EYE_Y);
    g.scale(side, 1);
    const socket = g.createRadialGradient(0, -2, 4, 0, -2, 40);
    socket.addColorStop(0, 'rgba(26,10,3,.96)');
    socket.addColorStop(0.6, 'rgba(26,10,3,.7)');
    socket.addColorStop(1, 'rgba(26,10,3,0)');
    g.fillStyle = socket;
    g.beginPath();
    g.ellipse(0, -2, 40, 27, 0, 0, TAU);
    g.fill();
    glow(0, 0, 36, (pose.state === 'idle' ? 0.3 : 0.5) * open, '255,150,35');
    // Looking up while thinking, at you while listening.
    const ix = pose.state === 'listening' ? 0 : Math.sin(u * TAU) * 2.2 * side;
    const iy = thinking ? -5 : -2.2;
    g.save();
    lids();
    g.clip();
    const ball = g.createRadialGradient(0, 0, 2, 0, 0, w);
    ball.addColorStop(0, '#3a1f10');
    ball.addColorStop(0.65, '#1c0c05');
    ball.addColorStop(1, '#0a0402');
    g.fillStyle = ball;
    g.fillRect(-w - 3, -22, 2 * w + 6, 44);
    glow(ix, iy, 14, 0.8, '255,170,40');
    for (let i = 0; i < 10; i++) {
      const a = i / 10 * TAU + u * TAU * side;
      rune(ix + Math.cos(a) * 8.6, iy + Math.sin(a) * 8.6, 7, 1, i, 1, a + TAU / 4);
    }
    g.globalAlpha = 1;
    g.strokeStyle = '#ff9a2e';
    g.lineWidth = 0.8;
    g.beginPath();
    g.arc(ix, iy, 12.5, 0, TAU);
    g.stroke();
    g.fillStyle = '#090300';
    g.beginPath();
    g.arc(ix, iy, 3.8, 0, TAU);
    g.fill();
    g.fillStyle = 'rgba(255,250,235,.95)';
    g.beginPath();
    g.arc(ix - 2.8 * side, iy - 0.6, 1.5, 0, TAU);
    g.fill();
    g.restore();
    g.lineCap = 'round';
    g.strokeStyle = '#2b0f04';
    g.lineWidth = 2.4;
    g.beginPath();
    g.moveTo(-w, 1.5);
    g.bezierCurveTo(-w * 0.55, -up, w * 0.35, -up * 1.12, w, -2.5);
    g.stroke();
    g.strokeStyle = 'rgba(255,176,100,.55)';
    g.lineWidth = 1.2;
    g.beginPath();
    g.moveTo(-w + 2, -4);
    g.bezierCurveTo(-w * 0.5, -up * 1.55 - 4, w * 0.4, -up * 1.65 - 4, w, -7);
    g.stroke();
    g.beginPath();
    g.moveTo(-w, 1.5);
    g.bezierCurveTo(-w * 0.4, low * 1.15, w * 0.5, low, w, -2.5);
    g.stroke();
    g.restore();
  };

  g.save();
  g.translate(FIGURE.width / 2, 46);
  g.scale(0.84, 0.84);
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.globalCompositeOperation = 'lighter';
  g.globalAlpha = 1;
  glow(0, 360, 310, 0.12);
  part([[[0, 254], [0, 286], 20, 30]], 100);
  torso();
  g.globalCompositeOperation = 'lighter';
  g.globalAlpha = 1;
  glow(0, 356 + breath, 48, 0.45 + m * 0.4, '255,190,80');
  for (const side of [-1, 1]) {
    const shoulderAt: Point = [side * 120, 315 + breath], elbow: Point = [side * 178, 452];
    const wrist: Point = [side * 104, 512 + Math.sin(u * TAU * 2) * 6];
    part([[shoulderAt, elbow, 40, 30], [elbow, wrist, 31, 20],
      ...hand(wrist, -Math.PI / 2 - side * 0.62, 1.2, 0.17, -side, 0.3)], 6000 + side * 800);
  }
  orb();
  shoulder(-1);
  shoulder(1);
  g.save();
  g.translate(0, 100);
  g.scale(0.74, 0.74);
  head();
  g.restore();
  g.restore();
}
