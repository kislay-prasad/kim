import { requestsMicOff } from './voiceMicrophone';
import { STOP_WORDS } from './voiceEcho';

// Nothing inside an active draft goes to the conversation or approval parser.
export function dictationInput(text: string, active: boolean) {
  const line = text.trim();
  if (active) {
    if (requestsMicOff(line) || STOP_WORDS.test(line)
        || /^(?:(?:hey )?kim[, ]+)?(?:finish|end|cancel|stop|pause) (?:the )?dictation[.!?]*$/i.test(line)) {
      return { type: 'pause' } as const;
    }
    return { type: 'append', text: line } as const;
  }
  if (/^(?:please )?(?:start|begin|open) (?:local )?dictation[.!?]*$/i.test(line)) {
    return { type: 'start', text: '' } as const;
  }
  const match = /^(?:please )?dictate\b[\s:,.!?-]*(.*)$/is.exec(line);
  return match ? { type: 'start', text: match[1] } as const : null;
}

export function appendDictation(previous: string, text: string) {
  if (!text) return previous;
  return previous + (previous && !/\s$/.test(previous) ? ' ' : '') + text;
}
