import { authHeaders, getBase } from './api';

export function voiceUrl(path: string, base: string): string {
  if (!path.startsWith('/v1/')) throw new Error('Expected a local API path.');
  const url = new URL(base || window.location.origin);
  if (!['http:', 'https:'].includes(url.protocol) ||
      !['localhost', '127.0.0.1', '[::1]'].includes(url.hostname) ||
      url.username || url.password) throw new Error('KIM voice requires a local service.');
  return url.origin + path;
}

export async function voiceFetch(path: string, init: RequestInit = {}) {
  const url = voiceUrl(path, getBase());
  if (typeof window !== 'undefined' && window.location.origin === 'http://tauri.localhost') {
    const { invoke } = await import('@tauri-apps/api/core');
    const [base, token] = await invoke<[string, string]>('desktop_voice_session');
    const destination = new URL(url);
    if (destination.origin !== base || !/^[0-9a-f]{64}$/.test(token)
        || !/^\/v1\/(ultron|speech)\//.test(destination.pathname)) {
      throw new Error('KIM voice requires this desktop’s local backend.');
    }
    if (destination.pathname.startsWith('/v1/ultron/')) {
      const headers = new Headers(init.headers);
      headers.set('X-KIM-Voice-Session', token);
      init = { ...init, headers };
    }
  }
  return fetch(url, { ...init, redirect: 'error', cache: 'no-store' });
}

export async function transcribeAudio(blob: Blob, filename: string, signal?: AbortSignal): Promise<{ text: string; ignored?: string }> {
  const form = new FormData();
  form.append('file', blob, filename);
  const response = await voiceFetch('/v1/speech/transcribe?local_only=true', {
    method: 'POST', headers: authHeaders(), body: form, signal,
  });
  if (!response.ok) throw new Error('Local transcription unavailable');
  return response.json();
}

export async function synthesizeSpeech(text: string, opts: { voiceId?: string; speed?: number; signal?: AbortSignal }) {
  const response = await voiceFetch('/v1/speech/synthesize?local_only=true', {
    method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ text, voice_id: opts.voiceId, speed: opts.speed }), signal: opts.signal,
  });
  if (!response.ok) throw new Error('Local speech unavailable');
  return response.blob();
}

export async function localOutputHealth(): Promise<{ available: boolean }> {
  const response = await voiceFetch('/v1/speech/tts/health', { headers: authHeaders() });
  if (!response.ok) return { available: false };
  const health = await response.json();
  return { available: health?.available === true && health.backend === 'kokoro' };
}
