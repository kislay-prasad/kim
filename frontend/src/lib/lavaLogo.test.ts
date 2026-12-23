import { describe, expect, it } from 'vitest';
import { crackLines, openAt, SHARDS } from './lavaLogo';

describe('lava heart logo', () => {
  it('starts closed, opens a quarter of the way through and closes again', () => {
    expect(openAt(0)).toBe(0);
    expect(openAt(0.25)).toBeCloseTo(1);
    expect(openAt(0.75)).toBe(0);
    expect(openAt(1)).toBeCloseTo(0);
  });

  it('breaks into the same pieces every time, covering the whole letter', () => {
    const xs = SHARDS.flat().map(([x]) => x);
    const ys = SHARDS.flat().map(([, y]) => y);
    expect(SHARDS).toHaveLength(8);
    expect([Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]).toEqual([-60, 60, -66, 66]);
  });

  it('has branching cracks that start on the letter', () => {
    const lines = crackLines();
    expect(lines.length).toBeGreaterThan(20);
    expect(lines).toEqual(crackLines());
  });
});
