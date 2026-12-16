import { useEffect, useRef, useState } from 'react';
import { X } from 'lucide-react';
import groups from '../lib/voiceExamples.json';

export function VoiceGuide({ close, prepare, hasDraft }: {
  close: () => void;
  prepare: (command: string) => void;
  hasDraft: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [query, setQuery] = useState('');
  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);
  const words = query.toLowerCase().trim().split(/\s+/);
  const visible = groups.map(({ title, hint, examples }) => ({
    title, hint, examples: examples.filter((example) =>
      words.every((word) => (title + ' ' + example).toLowerCase().includes(word))),
  })).filter((group) => group.examples.length);

  return (
    <dialog ref={dialog} className="jv-drawer jv-guide" aria-labelledby="guide-heading"
      onCancel={(event) => { event.preventDefault(); close(); }}>
      <div className="jv-drawer-head">
        <h2 id="guide-heading">Voice commands</h2>
        <button className="jv-icon" onClick={close} aria-label="Close voice commands"><X size={18} /></button>
      </div>
      <p className="jv-hint">Say “Hey Kim” in wake mode, then speak an example. Select a command to edit it before sending.</p>
      <input type="search" autoFocus value={query} onChange={(e) => setQuery(e.target.value)}
        aria-label="Search voice commands" placeholder="Search commands" />
      {hasDraft && <p role="status">Your draft is saved in the input. Clear it before selecting an example.</p>}
      {!visible.length && <p role="status">No examples found. Try “files” or “memory”.</p>}
      {visible.map(({ title, hint, examples }) => (
        <section key={title} className="jv-project">
          <h3>{title}</h3>
          <p className="jv-hint">{hint}</p>
          {examples.map((example) => (
            <button key={example} disabled={hasDraft} onClick={() => prepare(example)}>{example}</button>
          ))}
        </section>
      ))}
    </dialog>
  );
}
