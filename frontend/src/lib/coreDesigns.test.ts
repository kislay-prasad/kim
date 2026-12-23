import { describe, expect, it } from 'vitest';
import { coreLoops, DESIGNS, designOf } from './coreDesigns';

const flat = (loops: ReturnType<typeof coreLoops>) => loops.flatMap((l) => l.points);

describe('voice designs', () => {
  it('offers the two the owner picked', () => {
    expect(Object.keys(DESIGNS)).toEqual(['rings', 'knot']);
  });

  it('falls back to twin rings for anything unknown or old', () => {
    expect(designOf('knot')).toBe('knot');
    expect(designOf('neural')).toBe('rings');
    expect(designOf(undefined)).toBe('rings');
  });

  it.each(['rings', 'knot'] as const)('%s stays inside its circle, also when loud', (design) => {
    for (const [x, y] of flat(coreLoops(design, 3.7, 1))) {
      expect(Math.hypot(x, y)).toBeLessThanOrEqual(1);
    }
  });

  it.each(['rings', 'knot'] as const)('%s turns over time and swells with the voice', (design) => {
    const still = flat(coreLoops(design, 0, 0));
    expect(flat(coreLoops(design, 1, 0))).not.toEqual(still);
    expect(flat(coreLoops(design, 0, 1))).not.toEqual(still);
  });

  it('draws different shapes', () => {
    expect(coreLoops('rings', 0, 0).length).not.toBe(coreLoops('knot', 0, 0).length);
  });
});
