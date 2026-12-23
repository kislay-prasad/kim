/** Run `frame` on every animation frame, and on a timer while the window is
 * hidden: browsers stop animation frames there, and KIM must keep listening. */
export function startFrameLoop(frame: (t: number) => void, host = browserHost()): () => void {
  let raf: number | null = null;
  let timer: ReturnType<typeof setInterval> | null = null;
  const tick = (t: number) => {
    raf = host.requestAnimationFrame(tick);
    frame(t);
  };
  const halt = () => {
    if (raf !== null) host.cancelAnimationFrame(raf);
    if (timer !== null) clearInterval(timer);
    raf = timer = null;
  };
  const start = () => {
    halt();
    if (host.hidden) timer = setInterval(() => frame(host.now()), 50);
    else raf = host.requestAnimationFrame(tick);
  };
  const unwatch = host.onVisibility(start);
  start();
  return () => {
    unwatch();
    halt();
  };
}

function browserHost() {
  return {
    get hidden() { return document.hidden; },
    requestAnimationFrame: (cb: (t: number) => void) => window.requestAnimationFrame(cb),
    cancelAnimationFrame: (id: number) => window.cancelAnimationFrame(id),
    now: () => performance.now(),
    onVisibility(cb: () => void) {
      document.addEventListener('visibilitychange', cb);
      return () => document.removeEventListener('visibilitychange', cb);
    },
  };
}
