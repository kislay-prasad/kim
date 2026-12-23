import { authHeaders } from './api';
import { voiceFetch } from './localVoice';

export interface OnlineService {
  id: string;
  name: string;
  enabled: boolean;
}

export const ONLINE_SERVICES_CHANGED = 'kim-online-services-changed';

export const SERVICE_NAMES: Record<string, string> = {
  openai: 'OpenAI',
  anthropic: 'Anthropic',
  google: 'Google Gemini',
  openrouter: 'OpenRouter',
  atlascloud: 'Atlas Cloud',
  minimax: 'MiniMax',
};

const PATH = '/v1/ultron/online-services';
const LOCAL_ORGS = ['mlx-community/', 'bartowski/', 'unsloth/', 'lmstudio-community/'];

/** Which online service would answer for *model*, or null when it stays on this PC.
 *  Mirrors get_provider in the backend, which is what actually enforces the switch. */
export function serviceForModel(model: string, installed: string[]): string | null {
  if (!model || installed.includes(model)) return null;
  if (model === 'gpt-oss' || /^gpt-oss[:-]/.test(model)) return null;
  if (/^(gpt-|o1-|o3-|o4-|chatgpt-)/.test(model)) return 'openai';
  if (model.startsWith('claude-')) return 'anthropic';
  if (model.startsWith('gemini-')) return 'google';
  if (model.startsWith('MiniMax-')) return 'minimax';
  if (model.startsWith('atlascloud/')) return 'atlascloud';
  if (LOCAL_ORGS.some((org) => model.startsWith(org))) return null;
  return model.includes('/') ? 'openrouter' : null;
}

async function read(response: Response): Promise<OnlineService[]> {
  if (!response.ok) throw new Error('Could not reach the online service switches.');
  return (await response.json()).services;
}

export async function fetchOnlineServices(): Promise<OnlineService[]> {
  return read(await voiceFetch(PATH, { headers: authHeaders() }));
}

export async function setOnlineService(service: string, enabled: boolean): Promise<OnlineService[]> {
  const services = await read(await voiceFetch(PATH, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ service, enabled }),
  }));
  window.dispatchEvent(new Event(ONLINE_SERVICES_CHANGED));
  return services;
}
