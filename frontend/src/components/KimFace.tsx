import { forwardRef, useEffect, useRef } from 'react';

import { drawKim, FIGURE, mouthOpen } from '../lib/kimFigure';

// The voice window writes `data-state` and `data-mouth` while KIM talks.
export const KimFace = forwardRef<HTMLCanvasElement>(function KimFace(_, ref) {
  const canvas = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const el = canvas.current;
    const g = el?.getContext('2d');
    if (!el || !g) return;
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    let raf = 0, last = 0, open = 0;
    // Animation frames stop by themselves while the window is hidden.
    const frame = (now: number) => {
      raf = requestAnimationFrame(frame);
      // Half the rate while nothing is happening, to spare the laptop.
      const busy = el.dataset.state !== 'idle' && el.dataset.state !== undefined;
      if (now - last < (busy ? 33 : 66)) return;
      last = now;
      open += (mouthOpen(el.dataset.mouth) - open) * 0.5;
      const scale = Math.min(window.devicePixelRatio || 1, 1.5) * el.clientHeight / FIGURE.height || 1;
      const width = Math.round(FIGURE.width * scale), height = Math.round(FIGURE.height * scale);
      if (el.width !== width || el.height !== height) {
        el.width = width;
        el.height = height;
      }
      g.setTransform(scale, 0, 0, scale, 0, 0);
      g.clearRect(0, 0, FIGURE.width, FIGURE.height);
      drawKim(g, still ? 0 : now / 1000, { state: el.dataset.state || 'idle', open: open < 0.02 ? 0 : open });
    };
    raf = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(raf);
  }, []);

  return (
    <canvas
      ref={(el) => {
        canvas.current = el;
        if (typeof ref === 'function') ref(el);
        else if (ref) ref.current = el;
      }}
      className="kim-face"
      width={FIGURE.width}
      height={FIGURE.height}
      aria-hidden="true"
    />
  );
});
