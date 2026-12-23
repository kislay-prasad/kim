import { expect, it } from 'vitest';
import { carryOver } from './carryOver';

// The test run has no browser, so a stand-in for its storage.
function fakeStore(): Storage {
  const data = new Map<string, string>();
  return {
    get length() { return data.size; },
    key: (i: number) => [...data.keys()][i] ?? null,
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => { data.set(k, v); },
    removeItem: (k: string) => { data.delete(k); },
    clear: () => data.clear(),
  };
}

it('keeps settings saved under the old names, without overwriting newer ones', () => {
  const localStorage = fakeStore();
  localStorage.setItem('openjarvis-settings', '{"theme":"dark"}');
  localStorage.setItem('ultron.settings', '{"ultron":2,"rate":1.2}');
  localStorage.setItem('ultron.toured', '1');
  localStorage.setItem('kim.toured', 'newer');
  carryOver(localStorage);
  expect(localStorage.getItem('kim-settings')).toBe('{"theme":"dark"}');
  expect(JSON.parse(localStorage.getItem('kim.settings')!)).toEqual({ kim: 2, rate: 1.2 });
  expect(localStorage.getItem('kim.toured')).toBe('newer');
});
