import { useEffect, useRef } from 'react';
import { drawLava } from '../lib/lavaLogo';

const LOOP_MS = 5000;

/** The moving KIM logo. Holds still when the owner asks for reduced motion. */
export function LavaLogo({ size, className }: { size: number; className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    const g = canvas.getContext('2d');
    if (!g) return;
    canvas.width = canvas.height = Math.round(size * Math.min(window.devicePixelRatio || 1, 2));
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
      drawLava(g, canvas.width, 0);
      return;
    }
    let raf = 0;
    let last = -Infinity;
    const frame = (t: number) => {
      raf = requestAnimationFrame(frame);
      // 30 frames a second is enough for a logo.
      if (document.hidden || t - last < 32) return;
      last = t;
      drawLava(g, canvas.width, (t % LOOP_MS) / LOOP_MS);
    };
    raf = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(raf);
  }, [size]);
  return <canvas ref={ref} className={className} style={{ width: size, height: size }} aria-hidden />;
}
