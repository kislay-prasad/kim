import { describe, expect, it } from 'vitest';
import { coreLoops, DESIGNS, designOf, paletteFor, runeStreams, scriptGlyphs, toRunes } from './coreDesigns';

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

  it('streams free particles that never leave the circle', () => {
    for (const t of [0, 1.3, 4.7, 9.1]) {
      for (const p of runeStreams(t, 1)) expect(Math.hypot(p.x, p.y)).toBeLessThanOrEqual(1);
    }
    const particles = runeStreams(0, 0);
    expect(particles.filter((p) => p.rune !== null).length).toBeGreaterThan(100);
    expect(particles.filter((p) => p.rune === null).length).toBeGreaterThan(300);
  });

  it('never stops moving, and spreads with the voice', () => {
    expect(runeStreams(0.1, 0)).not.toEqual(runeStreams(0, 0));
    const spread = (level: number) => runeStreams(2, level).reduce((sum, p) => sum + Math.hypot(p.x, p.y), 0);
    expect(spread(1)).toBeGreaterThan(spread(0));
  });
});

describe('screen colours', () => {
  it('turns the whole screen gold for the humanoid, whatever orb design is saved', () => {
    expect(paletteFor('humanoid', 'rings')).toBe(DESIGNS.script);
    expect(paletteFor('humanoid', 'script')).toBe(DESIGNS.script);
    expect(paletteFor('orb', 'rings')).toBe(DESIGNS.rings);
  });
});
