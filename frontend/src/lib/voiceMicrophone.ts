import { voiceCommand } from './voiceSession';

export function requestsMicOff(text: string) {
  return /^(?:stop listening|turn off (?:the )?(?:mic|microphone))[.!?]*$/i.test(
    voiceCommand(text.trim(), true) ?? '',
  );
}

/** An OS permission prompt can outlive its window. Own all tracks until abort. */
export async function requestMicrophone(
  signal: AbortSignal,
  prepare: (stream: MediaStream) => Promise<void>,
  onLost: () => void,
): Promise<void> {
  if (signal.aborted) return;
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  const tracks = stream.getTracks();
  let released = false;

  function release() {
    if (released) return;
    released = true;
    signal.removeEventListener('abort', release);
    stream.removeEventListener('addtrack', lost);
    stream.removeEventListener('removetrack', lost);
    for (const track of tracks) track.removeEventListener('ended', lost);
    // A removed track may still be live. Release both sets exactly once.
    for (const track of new Set([...tracks, ...stream.getTracks()])) track.stop();
  }

  function lost() {
    if (released || signal.aborted) return;
    release();
    onLost();
  }

  if (signal.aborted) return release();
  if (!tracks.length || tracks.some((track) => track.kind !== 'audio' || track.readyState !== 'live')) {
    return lost();
  }
  signal.addEventListener('abort', release, { once: true });
  stream.addEventListener('addtrack', lost);
  stream.addEventListener('removetrack', lost);
  for (const track of tracks) track.addEventListener('ended', lost);
  try {
    await prepare(stream);
  } catch (error) {
    if (released) return;
    release();
    throw error;
  }
}

/** Keep tray transcripts invalid while this microphone is in use. */
export async function holdMicrophone(
  signal: AbortSignal,
  claim: (request: AbortSignal) => Promise<boolean>,
  lost: () => void,
) {
  const error = 'Could not coordinate with the tray. Check the local KIM service.';
  // The server returns voice to the tray after eight seconds. Count
  // from submission (the earliest possible server claim), including sleep.
  const checkpoint = () => {
    const wall = Date.now();
    const monotonic = performance.now();
    return (limit: number) => Date.now() < wall || Date.now() - wall >= limit
      || performance.now() - monotonic >= limit;
  };
  async function renew(first: boolean, previous?: (limit: number) => boolean) {
    if (signal.aborted) return;
    if (previous?.(8000)) return lost();
    const expired = checkpoint();
    const attempt = new AbortController();
    const stop = () => attempt.abort();
    signal.addEventListener('abort', stop, { once: true });
    const deadline = setTimeout(stop, 2500);
    try {
      // Aborting fetch alone cannot settle a stalled IPC credential request.
      const stopped = new Promise<false>((resolve) => {
        attempt.signal.addEventListener('abort', () => resolve(false), { once: true });
      });
      const granted = await Promise.race([claim(attempt.signal), stopped]);
      if (!granted || attempt.signal.aborted || expired(2500) || previous?.(8000)) {
        throw new Error(error);
      }
    } catch {
      if (signal.aborted) return;
      if (first) throw new Error(error);
      lost();
      return;
    } finally {
      clearTimeout(deadline);
      attempt.abort();
      signal.removeEventListener('abort', stop);
    }
    if (signal.aborted) return;
    const cancel = () => clearTimeout(next);
    const next = setTimeout(() => {
      signal.removeEventListener('abort', cancel);
      void renew(false, expired);
    }, 2000);
    signal.addEventListener('abort', cancel, { once: true });
  }
  await renew(true);
}
