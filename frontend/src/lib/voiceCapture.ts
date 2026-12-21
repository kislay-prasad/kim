// A recorder may contain the speaker tail even if the analyser only
// detects speech later. Require a new recording after the quiet interval.
export const TAIL_MS = 1500;

export function rotatePreviewRecording(
  input: { recStart: number; aboveSince: number; belowSince: number; speech: boolean },
  ended: number, now: number,
): boolean {
  return input.recStart < ended + TAIL_MS && now >= ended + TAIL_MS
    && !input.speech && !input.aboveSince && input.belowSince > 0 && now - input.belowSince >= 350;
}

/** Only a completed utterance may hand audio to Whisper. Never recycle a
 * recording across a turn, a device change or assistant playback. */
export class VoiceCapture {
  private current: { recorder: MediaRecorder; chunks: Blob[] } | null = null;

  get active() {
    return this.current !== null;
  }

  start(stream: MediaStream) {
    if (this.current) return;
    const mimeType = 'audio/webm;codecs=opus';
    const recorder = new MediaRecorder(stream, MediaRecorder.isTypeSupported(mimeType) ? { mimeType } : undefined);
    const chunks: Blob[] = [];
    recorder.ondataavailable = (event) => {
      if (event.data.size) chunks.push(event.data);
    };
    recorder.start();
    this.current = { recorder, chunks };
  }

  discard() {
    const capture = this.current;
    this.current = null;
    if (!capture) return;
    const { recorder, chunks } = capture;
    recorder.ondataavailable = null;
    chunks.length = 0;
    if (recorder.state !== 'inactive') recorder.stop();
  }

  /** Keep the analyser live for barge-in, but never record the announcement. */
  beginAnnouncement(
    phase: string,
    input: { speech: boolean; aboveSince: number },
    awakeUntil: number,
    now = Date.now(),
  ): boolean {
    if (now < awakeUntil) return false;
    if (phase !== 'idle' && (phase !== 'listening' || input.speech || input.aboveSince)) return false;
    this.discard();
    return true;
  }

  finish(): Promise<Blob | null> {
    const capture = this.current;
    this.current = null;
    if (!capture || capture.recorder.state === 'inactive') return Promise.resolve(null);
    const { recorder, chunks } = capture;
    return new Promise((resolve) => {
      const until = Date.now() + 2000;
      const finish = (result: Blob | null) => {
        clearTimeout(timeout);
        recorder.onerror = recorder.onstop = recorder.ondataavailable = null;
        chunks.length = 0;
        resolve(Date.now() >= until ? null : result);
      };
      const timeout = setTimeout(() => finish(null), 2000);
      recorder.onerror = () => finish(null);
      recorder.onstop = () => finish(new Blob(chunks, { type: recorder.mimeType || 'audio/webm' }));
      try { recorder.stop(); } catch { finish(null); }
    });
  }
}

/** A delayed timer after sleep must never turn an old recording into consent. */
export async function freshTranscript<T>(controller: AbortController, read: (signal: AbortSignal) => Promise<T>) {
  const end = Date.now() + 15000;
  const started = performance.now();
  const timer = setTimeout(() => controller.abort(), 15000);
  try {
    controller.signal.throwIfAborted();
    const value = await read(controller.signal);
    controller.signal.throwIfAborted();
    if (Date.now() >= end || performance.now() - started >= 15000) throw new Error('Stale recording');
    return value;
  } finally {
    clearTimeout(timer);
  }
}
