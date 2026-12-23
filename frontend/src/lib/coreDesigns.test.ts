import { describe, expect, it } from 'vitest';
import { coreLoops, DESIGNS, designOf, scriptGlyphs, toRunes } from './coreDesigns';

const points = (level: number, t: number) => coreLoops(t, level).flatMap((l) => l.points);
const said = [{ text: 'open youtube', who: 'you' as const, age: 1 }];

describe('voice designs', () => {
  it('offers twin rings and the ancient script', () => {
    expect(Object.keys(DESIGNS)).toEqual(['rings', 'script']);
  });

  it('moves an owner of the removed blue knot to the ancient script', () => {
    expect(designOf('knot')).toBe('script');
    expect(designOf('script')).toBe('script');
    expect(designOf('neural')).toBe('rings');
    expect(designOf(undefined)).toBe('rings');
  });

  it('keeps the twin rings inside their circle, turning and swelling', () => {
    for (const [x, y] of points(1, 3.7)) expect(Math.hypot(x, y)).toBeLessThanOrEqual(1);
    expect(points(0, 1)).not.toEqual(points(0, 0));
    expect(points(1, 0)).not.toEqual(points(0, 0));
  });

  it('writes words in runes', () => {
    expect(toRunes('Kim, go')).toBe('ᚲᛁᛗ᛫ᚷᛟ');
    expect(toRunes('  ')).toBe('');
    expect(toRunes('नमस्ते 7')).toMatch(/^[\u16a0-\u16ff]+$/);
  });

  it('runs your words around the core while they are fresh', () => {
    const count = (words: typeof said, who: string) => scriptGlyphs(words, 0, 0).filter((g) => g.who === who).length;
    expect(count(said, 'you')).toBe(toRunes('open youtube').length);
    expect(count([{ ...said[0], age: 60 }], 'you')).toBe(0);
    expect(count([], 'ring')).toBeGreaterThan(40);
  });

  it('keeps every rune inside the circle and moving', () => {
    const long = [{ text: 'a very long command '.repeat(9), who: 'kim' as const, age: 0 }, ...said];
    for (const g of scriptGlyphs(long, 2.2, 1)) expect(Math.hypot(g.x, g.y)).toBeLessThanOrEqual(1);
    expect(scriptGlyphs(said, 1, 0)).not.toEqual(scriptGlyphs(said, 0, 0));
  });
});
