// Only a leading address wakes the assistant. A name inside a request is data.
const wake = /^\s*(?:(?:hey|hi|okay|ok)[\s,]+)?(?:kim|ultrons?|ultran|altron|alltron|all tron|ul tron|ultra on)\b[\s,.!?]*/i;

export function voiceCommand(text: string, awake: boolean): string | null {
  if (!awake && !wake.test(text)) return null;
  return text.replace(wake, '').trim();
}

type Message = { role: string; content: string };

export function rememberTurn(history: Message[], user: string, answer: string, allowed: boolean): Message[] {
  if (!allowed || !answer) return history;
  return [...history.slice(-18), { role: 'user', content: user }, { role: 'assistant', content: answer }];
}
