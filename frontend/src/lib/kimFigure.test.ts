import { describe, expect, it } from 'vitest';
import { blinkAt, drawKim, FIGURE, mouthOpen, mouthRunes } from './kimFigure';

/** A canvas that records what was asked of it. */
function recorder() {
  const calls: { name: string; args: unknown[] }[] = [];
  const gradient = { addColorStop: () => undefined };
  const g = new Proxy({} as Record<string, unknown>, {
    get: (store, key: string) => key in store ? store[key] : (...args: unknown[]) => {
      calls.push({ name: key, args });
      return key.startsWith('create') ? gradient : undefined;
    },
  });
  return { g: g as unknown as CanvasRenderingContext2D, calls };
}

const height = (open: number) => {
  const ys = [0, 0.1, 0.2, 0.3].flatMap((t) => mouthRunes(open, t).map((r) => r.y));
  return Math.max(...ys) - Math.min(...ys);
};

describe('the KIM humanoid', () => {
  it('opens the rune mouth with the voice', () => {
    expect(mouthOpen('rest')).toBe(0);
    expect(mouthOpen('narrow')).toBeLessThan(mouthOpen('round'));
    expect(mouthOpen('round')).toBeLessThan(mouthOpen('open'));
    expect(mouthOpen(undefined)).toBe(0);
    expect(height(0)).toBe(0);
    expect(height(mouthOpen('open'))).toBeGreaterThan(height(mouthOpen('narrow')));
  });

  it('blinks briefly and otherwise keeps its eyes open', () => {
    const seen = Array.from({ length: 700 }, (_, i) => blinkAt(i / 100));
    expect(Math.min(...seen)).toBeLessThan(0.2);
    expect(seen.filter((v) => v === 1).length).toBeGreaterThan(600);
  });

  it.each(['idle', 'listening', 'thinking', 'speaking'])('draws itself while %s', (state) => {
    const { g, calls } = recorder();
    drawKim(g, 12.3, { state, open: 0.6 });
    expect(calls.filter((c) => c.name === 'fillText').length).toBeGreaterThan(100);
    const numbers = calls.flatMap((c) => c.args).filter((a) => typeof a === 'number');
    expect(numbers.every(Number.isFinite)).toBe(true);
    expect(calls.filter((c) => c.name === 'save').length).toBe(calls.filter((c) => c.name === 'restore').length);
    expect(calls.some((c) => c.name === 'drawImage')).toBe(false); // no picture assets
    expect(FIGURE.width).toBeGreaterThan(0);
  });
});
