import { describe, expect, it, vi } from 'vitest';
import { startFrameLoop } from './frameLoop';

function fakeHost() {
  const listeners: (() => void)[] = [];
  const host = {
    hidden: false,
    frames: new Map<number, (t: number) => void>(),
    next: 1,
    requestAnimationFrame(cb: (t: number) => void) { this.frames.set(this.next, cb); return this.next++; },
    cancelAnimationFrame(id: number) { this.frames.delete(id); },
    now: () => Date.now(),
    onVisibility(cb: () => void) { listeners.push(cb); return () => { listeners.splice(listeners.indexOf(cb), 1); }; },
    setHidden(value: boolean) { this.hidden = value; listeners.forEach((l) => l()); },
  };
  return host;
}

describe('the listening loop', () => {
  it('keeps running while the window is hidden, when animation frames stop', () => {
    vi.useFakeTimers();
    const host = fakeHost();
    const frame = vi.fn();
    const stop = startFrameLoop(frame, host);
    host.setHidden(true);
    vi.advanceTimersByTime(1000);
    expect(frame.mock.calls.length).toBeGreaterThan(10);
    stop();
    const calls = frame.mock.calls.length;
    vi.advanceTimersByTime(1000);
    expect(frame.mock.calls.length).toBe(calls);
    vi.useRealTimers();
  });

  it('goes back to animation frames when the window returns', () => {
    vi.useFakeTimers();
    const host = fakeHost();
    const frame = vi.fn();
    const stop = startFrameLoop(frame, host);
    host.setHidden(true);
    host.setHidden(false);
    vi.advanceTimersByTime(1000);
    expect(frame).not.toHaveBeenCalled();
    expect(host.frames.size).toBe(1);
    stop();
    vi.useRealTimers();
  });
});
