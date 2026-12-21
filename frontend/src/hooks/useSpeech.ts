import { useState, useCallback, useRef, useEffect, useLayoutEffect } from 'react';
import { useTtsStore } from '../lib/tts';
import { ChatRecording, localSpeechAvailable } from '../lib/chatRecording';

export type SpeechState = 'idle' | 'starting' | 'recording' | 'transcribing';

export function useSpeech(scope: string, enabled: boolean) {
  const [state, setState] = useState<SpeechState>('idle');
  const [error, setError] = useState<string | null>(null);
  const [available, setAvailable] = useState(false);
  const current = useRef<ChatRecording | null>(null);

  const cancel = useCallback(() => {
    const recording = current.current;
    current.current = null;
    recording?.cancel();
    setState('idle');
  }, []);

  useLayoutEffect(() => {
    setState('idle');
    const hide = () => { if (document.hidden) cancel(); };
    const unsubscribe = useTtsStore.subscribe(({ state }) => {
      if (state !== 'idle' && current.current) cancel();
    });
    document.addEventListener('visibilitychange', hide);
    return () => {
      unsubscribe();
      document.removeEventListener('visibilitychange', hide);
      current.current?.cancel();
      current.current = null;
    };
  }, [scope, enabled, cancel]);

  useEffect(() => {
    setAvailable(false);
    if (!enabled) return;
    const controller = new AbortController();
    localSpeechAvailable(controller.signal).then((ok) => {
      if (!controller.signal.aborted) setAvailable(ok);
    }).catch(() => undefined);
    return () => controller.abort();
  }, [enabled]);

  const startRecording = useCallback(async () => {
    if (!enabled || !available || document.hidden || current.current) return;
    useTtsStore.getState().stop();
    setError(null);
    const recording = new ChatRecording();
    current.current = recording;
    setState('starting');
    const lost = () => {
      if (current.current !== recording) return;
      cancel();
      setError('Recording stopped. Check microphone access, local service and the one-minute limit.');
    };
    try {
      await recording.start(lost);
      if (current.current === recording) setState('recording');
    } catch { lost(); }
  }, [enabled, available, cancel]);

  const stopRecording = useCallback(async () => {
    const recording = current.current;
    if (!recording || state !== 'recording') return '';
    setState('transcribing');
    try {
      const text = await recording.finish();
      return current.current === recording && !document.hidden ? text : '';
    } catch {
      if (current.current === recording) setError('No verified local transcript. Check Whisper and retry.');
      return '';
    } finally {
      if (current.current === recording) cancel();
    }
  }, [cancel, state]);

  return { state, error, available, startRecording, stopRecording, cancel };
}
