/** In-memory performance measurements. No transcript, audio, model input or identifiers. */
export class VoiceTiming {
  private recordingDone?: number;
  private recognized?: number;
  private reply?: number;
  private synthesis?: number;
  private scheduled?: number;

  constructor(private silence: number, private now = () => performance.now()) {}

  recorded() { this.recordingDone ??= this.now(); }
  transcribed() { this.recognized ??= this.now(); }
  text() { this.reply ??= this.now(); }
  preparing() { this.synthesis ??= this.now(); }
  audio() { this.scheduled ??= this.now(); }

  result() {
    const { silence, recordingDone, recognized, reply, synthesis, scheduled } = this;
    if (recordingDone === undefined || recognized === undefined || reply === undefined
        || synthesis === undefined || scheduled === undefined) return null;
    const times = [silence, recordingDone, recognized, reply, synthesis, scheduled];
    if (times.some((t, i) => !Number.isFinite(t) || t < 0 || (i > 0 && t < times[i - 1]))) return null;
    return {
      endpoint: Math.round(recordingDone - silence),
      whisper: Math.round(recognized - recordingDone),
      firstText: Math.round(reply - recognized),
      sentence: Math.round(synthesis - reply),
      output: Math.round(scheduled - synthesis),
      total: Math.round(scheduled - silence),
    };
  }
}
