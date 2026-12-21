/** One sentence playing and at most one more being prepared. Never skip
 * missing words and resume in the middle of an approval prompt. */
export class OrderedSpeech<T> {
  private preparing = Promise.resolve();
  private playing = Promise.resolve();
  private controller = new AbortController();
  private failed = false;

  constructor(
    private parent: AbortSignal,
    private prepare: (text: string, signal: AbortSignal) => Promise<T>,
    private play: (value: T) => Promise<void>,
  ) {
    if (parent.aborted) this.stop();
    else parent.addEventListener('abort', this.stop, { once: true });
  }

  private stop = () => this.controller.abort();

  add(text: string) {
    const { signal } = this.controller;
    this.preparing = this.preparing.then(async () => {
      if (signal.aborted) return;
      let value: T;
      try {
        const deadline = setTimeout(this.stop, 30000);
        try {
          const stopped = new Promise<never>((_, reject) => {
            signal.onabort = () => reject(new Error('Speech cancelled'));
          });
          value = await Promise.race([this.prepare(text, signal), stopped]);
        } finally {
          clearTimeout(deadline);
          signal.onabort = null;
        }
        await this.playing;
        if (signal.aborted) return;
        this.playing = this.play(value).catch(() => {
          this.failed = true;
          this.stop();
        });
      } catch {
        this.failed = true;
        this.stop();
      }
    });
  }

  async finish() {
    await this.preparing;
    await this.playing;
    this.parent.removeEventListener('abort', this.stop);
    return !this.failed && !this.controller.signal.aborted;
  }
}
