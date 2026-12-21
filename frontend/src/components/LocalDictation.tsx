import { useEffect, useRef } from 'react';

type Props = {
  text: string;
  status: string;
  active: boolean;
  edit: (text: string) => void;
  pause: () => void;
  start: () => void;
  close: () => void;
};

export function LocalDictation({ text, status, active, edit, pause, start, close }: Props) {
  const modal = useRef<HTMLDialogElement>(null);
  const editor = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    const dialog = modal.current!;
    dialog.showModal();
    const hide = () => { if (document.hidden) pause(); };
    document.addEventListener('visibilitychange', hide);
    return () => {
      document.removeEventListener('visibilitychange', hide);
      dialog.close();
    };
  }, [pause]);

  return (
    <dialog ref={modal} className="jv-dictation" aria-labelledby="dictation-title"
      onCancel={(event) => { event.preventDefault(); pause(); }}>
      <h2 id="dictation-title">Local dictation</h2>
      <p role="status">{status}</p>
      <p>Say “finish dictation” to pause. Commands and approvals stay as text.
        Select and copy anything you want to keep before closing.</p>
      <textarea ref={editor} aria-label="Dictated text" value={text} spellCheck={false}
        autoComplete="off" onChange={(event) => edit(event.target.value)} />
      <div>
        <button type="button" onClick={active ? pause : start}>{active ? 'Pause microphone' : 'Resume dictation'}</button>
        <button type="button" disabled={!text} onClick={() => { pause(); editor.current?.select(); }}>Select all</button>
        <button type="button" onClick={close}>Discard and close</button>
      </div>
    </dialog>
  );
}
