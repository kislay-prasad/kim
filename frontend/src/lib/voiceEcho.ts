import { TAIL_MS } from './voiceCapture';
import { requestsMicOff } from './voiceMicrophone';
import { voiceCommand } from './voiceSession';

export const STOP_WORDS = /^\s*(ok(ay)?\s+)?((kim|ultron)\s+)?(stop|wait|hold on|enough|shut up|quiet|ruko|bas|chup)\b[\s.!,]*(kim|ultron|please)?[\s.!]*$/i;

function words(text: string): string[] {
  return text.normalize('NFKC').toLowerCase().match(/[\p{L}\p{M}\p{N}']+/gu) ?? [];
}

function matches(heard: string, spoken: string) {
  return heard === spoken || (heard.length >= 4 && spoken.startsWith(heard.slice(0, 4)));
}

/** Reject a mixed transcript as a whole. Removing echoes can manufacture consent. */
export function filterPlayback(
  transcript: string,
  playback: string,
  speechStart: number,
  playbackEnd: number,
  previewRecordingStart?: number,
): string | null {
  const age = speechStart - playbackEnd;

  const command = voiceCommand(transcript, true) ?? '';
  // A complete stop or refusal should still work immediately after a prompt.
  if (STOP_WORDS.test(command) || requestsMicOff(transcript)
      || /^(no|nope|cancel|nahi)[.!?]*$/i.test(command)) return transcript;

  if (previewRecordingStart !== undefined && (
    !Number.isFinite(previewRecordingStart) || !Number.isFinite(playbackEnd)
    || !Number.isFinite(speechStart) || previewRecordingStart < playbackEnd + TAIL_MS
    || speechStart < previewRecordingStart
  )) return null;
  if (!playback || age >= 4000) return transcript;

  const heard = words(transcript);
  const spoken = words(playback);
  if (!spoken.length || !heard.length) return transcript;

  // A three-word run anywhere can leave a misleading prefix or suffix.
  for (let i = 0; i + 2 < heard.length; i++) {
    for (let j = 0; j + 2 < spoken.length; j++) {
      if (matches(heard[i], spoken[j]) && matches(heard[i + 1], spoken[j + 1])
          && matches(heard[i + 2], spoken[j + 2])) return null;
    }
  }

  if (age < TAIL_MS) {
    // Count short replies such as "yes" even after a wake word.
    const tokens = words(command);
    // A trailing courtesy word must not hide an echoed one-word reply.
    if (tokens.length === 2 && /^(please|sir|ultron)$/.test(tokens[1])
        && spoken.includes(tokens[0])) return null;
    const longer = tokens.filter((word) => word.length > 3);
    if (!longer.length) {
      if (tokens.length && tokens.every((word) => spoken.includes(word))) return null;
    } else {
      const overlap = longer.filter((word) => spoken.some((other) => matches(word, other)));
      if (overlap.length * 2 >= longer.length) return null;
    }
  }
  return transcript;
}
