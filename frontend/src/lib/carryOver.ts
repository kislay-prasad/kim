// Settings and history saved before the product became KIM.
const OLD: [RegExp, string][] = [
  [/^openjarvis-/, 'kim-'],
  [/^ultron\./, 'kim.'],
];

export function carryOver(store: Storage) {
  for (const key of Array.from({ length: store.length }, (_, i) => store.key(i)!)) {
    for (const [prefix, current] of OLD) {
      const next = key.replace(prefix, current);
      if (next === key || store.getItem(next) !== null) continue;
      const value = store.getItem(key) ?? '';
      store.setItem(next, next === 'kim.settings' ? value.replace('"ultron":', '"kim":') : value);
    }
  }
}

try {
  carryOver(localStorage);
} catch { /* storage unavailable */ }
