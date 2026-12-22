import { useEffect, useState } from 'react';
import { apiFetch } from '../api/client';
import { ptBR } from '../i18n/pt-BR';
import { ActionCard, type PendingAction } from './ActionCard';

type GoogleStatus = { status: 'connected' | 'disconnected' | 'expired' | 'unavailable'; email?: string };
export function Connections() {
  const [google, setGoogle] = useState<GoogleStatus | null>(null);
  const [actions, setActions] = useState<PendingAction[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let cancelled = false;
    Promise.all([apiFetch('/api/integrations/google').then(r => r.json()), apiFetch('/api/actions').then(r => r.json())])
      .then(([status, items]: [GoogleStatus, PendingAction[]]) => { if (!cancelled) { setGoogle(status); setActions(items.slice(-1)); } })
      .catch(() => { if (!cancelled) setError(ptBR.error.network); });
    return () => { cancelled = true; };
  }, []);
  async function connect() {
    setBusy(true); setError('');
    try {
      const response = await apiFetch('/api/oauth/google/start', { method: 'POST' });
      const { url } = await response.json();
      if (new URL(url).origin !== 'https://accounts.google.com') throw new Error();
      window.location.assign(url);
    } catch { setError(ptBR.connections.setupError); setBusy(false); }
  }
  async function test() {
    setBusy(true); setError('');
    try {
      const response = await apiFetch('/api/actions/test', { method: 'POST' });
      setActions([await response.json()]);
    } catch { setError(ptBR.connections.testError); }
    finally { setBusy(false); }
  }
  return <section className="connections">
    <h2>{ptBR.connections.title}</h2>
    <h3>{ptBR.connections.google}</h3>
    <p>{google ? ptBR.connections[google.status] : ptBR.connections.loading}</p>
    {google?.email && <p>{google.email}</p>}
    <button disabled={busy} onClick={() => void connect()}>{google?.status === 'connected' || google?.status === 'expired' ? ptBR.connections.reconnect : ptBR.connections.connect}</button>
    {import.meta.env.VITE_ENABLE_TEST_ACTION === 'true' && <button disabled={busy} onClick={() => void test()}>{ptBR.connections.test}</button>}
    {error && <p role="alert">{error}</p>}
    {actions.map(action => <ActionCard key={action.id} action={action} />)}
  </section>;
}
