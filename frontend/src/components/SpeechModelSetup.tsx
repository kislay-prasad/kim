import { useCallback, useEffect, useState } from 'react';
import { ensureSpeechModel, type SpeechModelState } from '../lib/speechModel';

/** A small notice while the desktop app fetches what it needs to hear you. */
export function SpeechModelSetup() {
  const [state, setState] = useState<SpeechModelState>('ready');
  const start = useCallback(() => void ensureSpeechModel(setState), []);
  useEffect(() => start(), [start]);

  if (state === 'ready') return null;
  return (
    <div
      role="status"
      className="fixed left-1/2 top-3 z-[100] -translate-x-1/2 rounded-xl px-4 py-2 text-sm shadow-lg"
      style={{ background: '#1a100a', color: '#fff1e0', border: '1px solid #ff9a2e' }}
    >
      {state === 'downloading' ? (
        'Getting the speech model (about 150 MB, only once). KIM can’t hear you until it finishes.'
      ) : (
        <>
          KIM couldn’t get the speech model. Check the internet.{' '}
          <button className="underline" onClick={start}>Try again</button>
        </>
      )}
    </div>
  );
}
