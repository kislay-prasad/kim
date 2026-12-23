// Only a leading address wakes the assistant. A name inside a request is data.
// The second branch is how speech-to-text mishears "Kim"; it needs the "hey".
const wake = /^\s*(?:(?:(?:hey|hi|okay|ok)[\s,]+)?(?:kim|ultrons?|ultran|altron|alltron|all tron|ul tron|ultra on)|hey[\s,]*(?:kim|kym|keem|khim|kimm|gim|tim))\b[\s,.!?]*/i;

export function voiceCommand(text: string, awake: boolean): string | null {
  if (!awake && !wake.test(text)) return null;
  return text.replace(wake, '').trim();
}

type Message = { role: string; content: string };

export function rememberTurn(history: Message[], user: string, answer: string, allowed: boolean): Message[] {
  if (!allowed || !answer) return history;
  return [...history.slice(-18), { role: 'user', content: user }, { role: 'assistant', content: answer }];
}

// Compare the scheduled time with playback time, including after a suspended tab resumes.
export function canAnnounceEvent(event: { kind: string; ts?: number }, now = Date.now()) {
  if (event.kind !== 'reminder') return true;
  if (typeof event.ts !== 'number') return false;
  const age = now - event.ts * 1000;
  return age >= 0 && age < 600_000;
}

// Track the whole prompt. A final successful sentence cannot repair a missing one.
export class PreviewPlayback {
  private scheduled = 0;
  private delivered = 0;

  schedule() { this.scheduled++; }
  played() { this.delivered++; }

  receipt(id: string | null, streamComplete: boolean): string | null {
    return streamComplete && this.scheduled > 0 && this.delivered === this.scheduled ? id : null;
  }
}
