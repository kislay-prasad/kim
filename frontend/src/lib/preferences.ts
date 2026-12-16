// Shared by both settings views. Server tokens belong only to a running client.
const key = 'openjarvis-settings';

export function savePreferences(settings: object): void {
  const safe = { ...settings } as Record<string, unknown>;
  delete safe.apiKey;
  localStorage.setItem(key, JSON.stringify(safe));
}

export function readPreferences(): Record<string, unknown> {
  const raw = localStorage.getItem(key);
  if (!raw) return {};
  const parsed = JSON.parse(raw);
  if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') return {};
  if (Object.prototype.hasOwnProperty.call(parsed, 'apiKey')) {
    delete parsed.apiKey;
    savePreferences(parsed);
  }
  return parsed;
}
