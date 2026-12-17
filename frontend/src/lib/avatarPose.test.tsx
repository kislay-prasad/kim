import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { KimFace } from '../components/KimFace';
import { avatarPose, mouthPose } from './avatarPose';

function tone(hz: number, amp: number, rate = 48000) {
  return Float32Array.from({ length: 1024 }, (_, i) => amp * Math.sin(i * hz * 2 * Math.PI / rate));
}

describe('offline face', () => {
  it('uses local shapes without a scan, scripts or network assets', () => {
    const svg = renderToStaticMarkup(<KimFace />);
    expect(svg).not.toMatch(/<image|<script|<iframe|href=|https:|url\([^#]/i);
    for (const pose of ['rest', 'narrow', 'open', 'round']) {
      expect(svg).toContain('lip ' + pose);
    }
  });

  it('resets on silence, interrupted speech, or unavailable playback', () => {
    expect(mouthPose(tone(200, 0))).toBe('rest');
    expect(mouthPose(new Float32Array([NaN]))).toBe('rest');
    for (const p of ['idle', 'listening', 'thinking'] as const) {
      expect(avatarPose(p, 'idle', tone(220, 0.5)).mouth).toBe('rest');
    }
    expect(avatarPose('speaking', 'idle', null).mouth).toBe('rest');
    expect(avatarPose('idle', 'speaking', null)).toEqual({ state: 'speaking', mouth: 'rest' });
  });

  it.each([44100, 48000])('changes pose within one 1024-sample output window at %i Hz', rate => {
    expect(1024 / rate).toBeLessThan(0.025);
    const seq = [[220, 0], [220, 0.06], [220, 0.3], [5000, 0.15], [220, 0]];
    expect(seq.map(([hz, amp]) => avatarPose('speaking', 'idle', tone(hz, amp, rate)).mouth))
      .toEqual(['rest', 'round', 'open', 'narrow', 'rest']);
  });
});
