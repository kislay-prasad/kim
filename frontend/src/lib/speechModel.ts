/** KIM cannot understand speech until the Whisper model is on this PC. The
 * installer does not carry it, so the app fetches it once, about 150 MB. */
import { authHeaders } from './api';
import { voiceFetch } from './localVoice';

export type SpeechModelState = 'ready' | 'downloading' | 'failed';
type Status = { ready: boolean; downloading: boolean; error: string };

async function ask(method: 'GET' | 'POST'): Promise<Status> {
  const response = await voiceFetch('/v1/speech/model', method === 'GET'
    ? { headers: authHeaders() }
    : { method, headers: authHeaders({ 'Content-Type': 'application/json' }), body: '{"confirm":true}' });
  if (!response.ok) throw new Error('Speech model unavailable');
  return response.json();
}

export async function ensureSpeechModel(
  show: (state: SpeechModelState) => void,
  io = { request: ask, wait: () => new Promise<void>((done) => setTimeout(done, 2000)) },
): Promise<void> {
  try {
    let status = await io.request('GET');
    if (status.ready) return show('ready');
    show('downloading');
    status = await io.request('POST');
    while (status.downloading) {
      await io.wait();
      status = await io.request('GET');
    }
    show(status.ready ? 'ready' : 'failed');
  } catch {
    show('failed');
  }
}
