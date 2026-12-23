import { useCallback, useEffect, useState } from 'react';
import { Cloud } from 'lucide-react';
import {
  ONLINE_SERVICES_CHANGED,
  SERVICE_NAMES,
  fetchOnlineServices,
  serviceForModel,
  setOnlineService,
  type OnlineService,
} from '../lib/onlineServices';

/** Current switches. A service is only ever "on" when the backend says so. */
export function useOnlineServices() {
  const [services, setServices] = useState<OnlineService[]>([]);
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    try {
      setServices(await fetchOnlineServices());
      setError('');
    } catch (e: any) {
      setServices([]);
      setError(e?.message || 'Could not read the online service switches.');
    }
  }, []);

  useEffect(() => {
    void refresh();
    window.addEventListener(ONLINE_SERVICES_CHANGED, refresh);
    return () => window.removeEventListener(ONLINE_SERVICES_CHANGED, refresh);
  }, [refresh]);

  const toggle = async (id: string, enabled: boolean) => {
    try {
      setServices(await setOnlineService(id, enabled));
      setError('');
    } catch (e: any) {
      setError(e?.message || 'Could not change the switch.');
    }
  };

  const isEnabled = (id: string) => services.some((s) => s.id === id && s.enabled);
  return { isEnabled, toggle, error };
}

export function ServiceSwitch({
  name,
  enabled,
  onChange,
}: {
  name: string;
  enabled: boolean;
  onChange: (enabled: boolean) => void;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={enabled}
      aria-label={`Use ${name}`}
      onClick={() => onChange(!enabled)}
      className="px-2.5 py-1 rounded-full text-[11px] shrink-0 cursor-pointer"
      style={{
        border: `1px solid ${enabled ? 'var(--color-accent)' : 'var(--color-border)'}`,
        background: enabled ? 'var(--color-accent-subtle)' : 'transparent',
        color: enabled ? 'var(--color-accent)' : 'var(--color-text-tertiary)',
      }}
    >
      {enabled ? 'On' : 'Off'}
    </button>
  );
}

export function OnlineNotice({ name, enabled }: { name: string; enabled: boolean }) {
  return (
    <div
      role="status"
      className="flex items-center gap-1.5 text-[11px]"
      style={{ color: enabled ? 'var(--color-accent)' : 'var(--color-error)' }}
    >
      <Cloud size={12} />
      {enabled
        ? `Online: this chat is sent to ${name}. Your saved memory and PC tools are not.`
        : `${name} is off, so nothing is sent. Turn it on in Settings or pick a local model.`}
    </div>
  );
}

/** Shows the notice only when the selected model is an online one. */
export function SelectedModelNotice({ model, installed }: { model: string; installed: string[] }) {
  const service = serviceForModel(model, installed);
  const { isEnabled } = useOnlineServices();
  if (!service) return null;
  return <OnlineNotice name={SERVICE_NAMES[service] ?? service} enabled={isEnabled(service)} />;
}

export function OnlineServiceSettings() {
  const { isEnabled, toggle, error } = useOnlineServices();
  return (
    <div className="flex flex-col gap-2 w-full">
      {Object.entries(SERVICE_NAMES).map(([id, name]) => (
        <div key={id} className="flex items-center justify-between gap-3 text-xs">
          <span>{name}</span>
          <ServiceSwitch name={name} enabled={isEnabled(id)} onChange={(on) => void toggle(id, on)} />
        </div>
      ))}
      {error && <span className="text-xs" style={{ color: 'var(--color-error)' }}>{error}</span>}
    </div>
  );
}
