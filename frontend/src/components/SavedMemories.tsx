import { voiceFetch } from '../lib/localVoice';
import { useState } from 'react';
import { authHeaders } from '../lib/api';

type Entry = {
  id: number;
  fact: string;
  timestamp: number;
  source?: 'approved_save' | 'approved_edit' | 'unknown';
  created_at?: number | null;
};

type Controls = { hasDraft: boolean; prepare: (text: string) => void };

export function MemoryEntry({ entry, hasDraft, prepare }: Controls & { entry: Entry }) {
  const { id, fact, timestamp, source, created_at } = entry;
  const created = (source === 'approved_save' || source === 'approved_edit') && created_at != null
    ? new Date(created_at * 1000).toLocaleString()
    : null;
  return <article aria-label={`Memory ${id}`} style={{ overflowWrap: 'anywhere' }}>
    <small>#{id} · {created ? `Approved save · ${created}` : 'Original source unknown'}</small>
    {(source === 'approved_edit' || !created) && <div>
      <small>{source === 'approved_edit' ? 'Approved edit' : 'Last recorded'} · {new Date(timestamp * 1000).toLocaleString()}</small>
    </div>}
    <p>{fact}</p>
    <button className="jv-reset" disabled={hasDraft} aria-label={`Edit memory ${id}`}
      onClick={() => prepare(`Edit memory ${id} to ${fact}`)}>Edit</button>{' '}
    <button className="jv-reset" disabled={hasDraft} aria-label={`Delete memory ${id}`}
      onClick={() => prepare(`Delete memory ${id}`)}>Delete</button>
  </article>;
}

export function SavedMemories({ prepare, hasDraft }: Controls) {
  const [items, setItems] = useState<Entry[] | null>(null);
  const [status, setStatus] = useState('');
  const [loading, setLoading] = useState(false);
  const load = async () => {
    setLoading(true);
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
    } finally {
      setLoading(false);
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
    <button className="jv-reset" disabled={loading} onClick={() => items ? (setItems(null), setStatus('')) : void load()}>
      {items ? 'Hide memories' : 'Saved memories'}
    </button>
    <span role="status">{status}</span>
    {!!items?.length && <>
      <p>{hasDraft
        ? 'Finish or clear your chat draft before editing or deleting a memory.'
        : 'Review the command in chat before sending it. KIM asks before making changes.'}</p>
      {items.map(entry => <MemoryEntry key={entry.id} entry={entry} hasDraft={hasDraft} prepare={prepare} />)}
      <button className="jv-reset" onClick={saveCopy}>Export JSON</button>
    </>}
  </section>;
}
