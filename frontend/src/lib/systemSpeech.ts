/** Never leave voice selection to an implicit, potentially remote browser default. */
export function localVoice(
  inventory: SpeechSynthesisVoice[],
  name: string,
  hindi = false,
): SpeechSynthesisVoice | undefined {
  const voices = inventory.filter((v) => v.localService === true);
  if (hindi) return voices.find((v) => /^hi-IN$/i.test(v.lang));
  const english = voices.filter((v) => /^en(?:-|$)/i.test(v.lang));
  if (name) return english.find((v) => v.name === name);
  return (
    english.find((v) => /Ryan.*Natural|Thomas.*Natural/i.test(v.name)) ||
    english.find((v) => /en-GB/i.test(v.lang) && /Natural/i.test(v.name)) ||
    english.find((v) => /George|Ryan/i.test(v.name)) ||
    english.find((v) => /en-GB/i.test(v.lang)) ||
    english[0]
  );
}

export function installedVoices(): SpeechSynthesisVoice[] {
  try {
    return globalThis.speechSynthesis?.getVoices().filter((v) => v.localService === true) ?? [];
  } catch {
    return [];
  }
}

type Playback = 'done' | 'unavailable' | 'failed' | 'stopped';

export async function speakLocal(
  text: string, name: string, rate: number, signal: AbortSignal, onStart?: () => void,
): Promise<Playback> {
  if (signal.aborted) return 'stopped';
  const voice = localVoice(installedVoices(), name, /[\u0900-\u097f]/.test(text));
  if (!voice || typeof SpeechSynthesisUtterance === 'undefined') return 'unavailable';
  try {
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.rate = rate;
    return await new Promise<Playback>((resolve) => {
      const stop = () => finish('stopped');
      const timer = setTimeout(() => finish('failed'), 90_000);
      function finish(result: Playback) {
        clearTimeout(timer);
        signal.removeEventListener('abort', stop);
        utterance.onstart = utterance.onend = utterance.onerror = null;
        if (result !== 'done') {
          try { globalThis.speechSynthesis.cancel(); } catch { /* engine unavailable */ }
        }
        resolve(result);
      }
      signal.addEventListener('abort', stop, { once: true });
      utterance.onstart = () => onStart?.();
      utterance.onend = () => finish('done');
      utterance.onerror = () => finish('failed');
      try { globalThis.speechSynthesis.speak(utterance); } catch { finish('failed'); }
    });
  } catch {
    return 'failed';
  }
}
