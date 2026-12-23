import { authHeaders } from './api';
import { voiceFetch } from './localVoice';

// An approval preview belongs to the chat that asked for it.
const previews = new Map<string, string>();

function post(path: string, body: unknown) {
  return voiceFetch(path, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(body),
  });
}

/** Run a typed message as a command. Null means it is ordinary chat. */
export async function runCommand(
  chatId: string,
  messages: { role: string; content: string }[],
): Promise<string | null> {
  const preview = previews.get(chatId) ?? null;
  previews.delete(chatId);
  try {
    const response = await post('/v1/ultron/command', {
      conversation_id: `chat-${chatId}`,
      messages,
      preview_id: preview,
    });
    if (!response.ok) return null;
    const result = await response.json();
    if (!result.handled) return null;
    if (result.preview_id) previews.set(chatId, result.preview_id);
    return String(result.text);
  } catch {
    return null;
  }
}

/** Show due timers and reminders on whichever screen is open. */
export async function deliverAlerts(show: (text: string) => void): Promise<void> {
  try {
    const response = await voiceFetch('/v1/ultron/events?client=app', { headers: authHeaders() });
    if (!response.ok) return;
    for (const event of (await response.json()).events ?? []) {
      show(event.text);
      if (event.receipt) await post('/v1/ultron/events/received', { receipt: event.receipt });
    }
  } catch {
    // The local service is not up yet. The notice stays queued.
  }
}
