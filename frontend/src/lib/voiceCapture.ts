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
      recorder.onerror = () => resolve(null);
      recorder.onstop = () => resolve(new Blob(chunks, { type: recorder.mimeType || 'audio/webm' }));
      recorder.stop();
    });
  }
}
