import { useEffect, useState } from 'react';
import { X } from 'lucide-react';
import { authHeaders } from '../lib/api';
import { voiceFetch } from '../lib/localVoice';

type Project = { id: number; name: string; details: Record<string, string> };
const fields = ['objective', 'decision', 'milestone', 'deadline', 'blocker', 'task'];

export function VoiceProjects({ close, prepare, hasDraft }: { hasDraft: boolean; close: () => void; prepare: (command: string) => void }) {
  const [items, setItems] = useState<Project[]>([]);
  const [status, setStatus] = useState('Reading local projects…');
  useEffect(() => {
    const controller = new AbortController();
    voiceFetch('/v1/ultron/projects', { headers: authHeaders(), signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error();
        return response.json();
      })
      .then(({ projects }) => {
        setItems(projects);
        setStatus(projects.length ? '' : 'No projects yet. Try “Create project Atlas”.');
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus('Could not load local projects.');
      });
    return () => controller.abort();
  }, []);

  return (
    <div className="jv-scrim" onClick={close}>
      <aside className="jv-drawer" role="dialog" aria-label="Projects" aria-modal="true" onClick={(e) => e.stopPropagation()}>
        <div className="jv-drawer-head">
          <h2>Projects</h2>
          <button className="jv-icon" onClick={close} aria-label="Close projects" autoFocus><X size={18} /></button>
        </div>
        <p className="jv-hint">Choose a field to prepare a command. Complete it in the chat box, then review the change before confirming.</p>
        {hasDraft && <p role="status">Your draft is saved. Clear the chat input before preparing a project change.</p>}
        <button className="jv-reset" disabled={hasDraft} onClick={() => prepare('Create project ')}>New project</button>
        <span role="status">{status}</span>
        {items.map(({ id, name, details }) => (
          <article className="jv-project" key={id}>
            <h3>#{id} · {name}</h3>
            {fields.map((field) => (
              <div key={field} className="jv-project-field">
                <button disabled={hasDraft} onClick={() => prepare(`Set project ${id} ${field} to ${details[field] ?? ''}`)}>
                  <small>{field}</small>
                  <span>{details[field] ?? (field === 'deadline' ? 'Add date · YYYY-MM-DD' : 'Add ' + field)}</span>
                </button>
                {details[field] && (
                  <button disabled={hasDraft} aria-label={`Review clearing ${field} for ${name}`}
                    onClick={() => prepare(`Clear project ${id} ${field}`)}>Clear</button>
                )}
              </div>
            ))}
            <button disabled={hasDraft} onClick={() => prepare(`Delete project ${id}`)}>Review deletion</button>
          </article>
        ))}
      </aside>
    </div>
  );
}
