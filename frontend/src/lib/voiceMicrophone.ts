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
  async function renew(first: boolean) {
    if (signal.aborted) return;
    const attempt = new AbortController();
    const stop = () => attempt.abort();
    signal.addEventListener('abort', stop, { once: true });
    const deadline = setTimeout(stop, 2500);
    try {
      if (!await claim(attempt.signal) || attempt.signal.aborted) throw new Error(error);
    } catch {
      if (signal.aborted) return;
      if (first) throw new Error(error);
      lost();
      return;
    } finally {
      clearTimeout(deadline);
      signal.removeEventListener('abort', stop);
    }
    if (signal.aborted) return;
    const cancel = () => clearTimeout(next);
    const next = setTimeout(() => {
      signal.removeEventListener('abort', cancel);
      void renew(false);
    }, 2000);
    signal.addEventListener('abort', cancel, { once: true });
  }
  await renew(true);
}
