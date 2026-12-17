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
): Promise<void> {
  if (signal.aborted) return;
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  const release = () => stream.getTracks().forEach((track) => track.stop());
  if (signal.aborted) return release();
  signal.addEventListener('abort', release, { once: true });
  try {
    await prepare(stream);
  } catch (error) {
    signal.removeEventListener('abort', release);
    if (!signal.aborted) {
      release();
      throw error;
    }
  }
}
