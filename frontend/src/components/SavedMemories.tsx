import { voiceFetch } from '../lib/localVoice';
import { useState } from 'react';
import { authHeaders } from '../lib/api';

type Entry = { id: number; fact: string; timestamp: number };

export function SavedMemories({ prepare }: { prepare: (text: string) => void }) {
  const [items, setItems] = useState<Entry[] | null>(null);
  const [status, setStatus] = useState('');
  const load = async () => {
    setStatus('Reading local memories…');
    try {
      const response = await voiceFetch('/v1/ultron/memories', { headers: authHeaders(), cache: 'no-store' });
      if (!response.ok) throw new Error();
      const data = await response.json();
      setItems(data.memories);
      setStatus(data.memories.length ? '' : 'No saved memories yet.');
    } catch {
      setItems(null);
      setStatus('Could not read local memories.');
    }
  };
  const saveCopy = () => {
    if (!items?.length || !window.confirm('Save all listed memories to an unencrypted JSON file on this device?')) return;
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([JSON.stringify(items, null, 2)], { type: 'application/json' }));
    link.download = 'kim-memories.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };

  return <section aria-label="Saved memories" style={{ display: 'grid', gap: 10 }}>
    <button className="jv-reset" onClick={() => items ? (setItems(null), setStatus('')) : void load()}>
      {items ? 'Hide memories' : 'Saved memories'}
    </button>
    <span role="status">{status}</span>
    {!!items?.length && <>
      <p>Choose a command, review it in the chat box, then send it. KIM asks before changing anything.</p>
      {items.map(({ id, fact, timestamp }) => <div key={id} style={{ overflowWrap: 'anywhere' }}>
        <small>#{id} · {new Date(timestamp * 1000).toLocaleString()}</small>
        <p>{fact}</p>
        <button className="jv-reset" onClick={() => prepare(`Edit memory ${id} to ${fact}`)}>Edit</button>{' '}
        <button className="jv-reset" onClick={() => prepare(`Delete memory ${id}`)}>Delete</button>
      </div>)}
      <button className="jv-reset" onClick={saveCopy}>Export JSON</button>
    </>}
  </section>;
}
