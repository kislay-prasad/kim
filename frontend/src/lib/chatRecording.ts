import { authHeaders } from './api';
import { transcribeAudio, voiceFetch } from './localVoice';
import { VoiceCapture } from './voiceCapture';
import { holdMicrophone, requestMicrophone } from './voiceMicrophone';

export async function claimVoiceInput(signal: AbortSignal) {
  const response = await voiceFetch('/v1/ultron/microphone', {
    method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: '{}', signal,
  });
  return response.ok && (await response.json())?.listening === true;
}

export async function localSpeechAvailable(signal: AbortSignal) {
  const response = await voiceFetch('/v1/speech/health', { headers: authHeaders(), signal });
  if (!response.ok) return false;
  const health = await response.json();
  return health?.available === true && health.backend === 'faster-whisper';
}

// One recording owns its stream, transcript and timers. It can only return a draft.
export class ChatRecording {
  private capture = new VoiceCapture();
  private mic = new AbortController();
  private transcript = new AbortController();
  private timer?: ReturnType<typeof setTimeout>;

  cancel() {
    clearTimeout(this.timer);
    this.transcript.abort();
    this.mic.abort();
    this.capture.discard();
  }

  async start(lost: () => void) {
    const fail = () => { this.cancel(); lost(); };
    await requestMicrophone(this.mic.signal, async (stream) => {
      await holdMicrophone(this.mic.signal, claimVoiceInput, fail);
      this.mic.signal.throwIfAborted();
      this.capture.start(stream);
      this.timer = setTimeout(fail, 60000);
    }, fail);
    this.mic.signal.throwIfAborted();
  }

  async finish() {
    if (!this.capture.active) throw new Error('No active recording.');
    clearTimeout(this.timer);
    const expires = Date.now() + 30000;
    this.timer = setTimeout(() => this.cancel(), 30000);
    const { signal } = this.transcript;
    try {
      const stopped = this.capture.finish();
      this.mic.abort();
      const blob = await Promise.race([
        stopped,
        new Promise<never>((_, reject) =>
          signal.addEventListener('abort', () => reject(new Error('Recording cancelled.')), { once: true })),
      ]);
      signal.throwIfAborted();
      if (!blob?.size || Date.now() >= expires) throw new Error('Recording incomplete.');
      const result = await transcribeAudio(blob, 'chat.webm', signal);
      signal.throwIfAborted();
      if (Date.now() >= expires || result.ignored || !result.text?.trim()) {
        throw new Error('No verified speech.');
      }
      return result.text.trim();
    } finally {
      this.cancel();
    }
  }
}
