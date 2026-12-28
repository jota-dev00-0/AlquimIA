import { useEffect, useState } from 'react';
import { apiFetch } from '../api/client';
import { ActionCard, type PendingAction } from './ActionCard';

function decodeKey(key: string): ArrayBuffer {
  const raw = atob((key + '='.repeat((4 - key.length % 4) % 4)).replace(/-/g, '+').replace(/_/g, '/'));
  return Uint8Array.from(raw, c => c.charCodeAt(0)).buffer;
}

export function Routine() {
  const [scores, setScores] = useState([3, 3, 3]);
  const [message, setMessage] = useState('');
  const [action, setAction] = useState<PendingAction | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    apiFetch('/api/routine/checkin').then(r => r.json()).then(row => {
      if (row) setScores([row.sleep, row.mood, row.energy]);
    }).catch(() => {});
  }, []);
  async function save() {
    setBusy(true);
    try {
      const row = await (await apiFetch('/api/routine/checkin', { method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sleep: scores[0], mood: scores[1], energy: scores[2] }) })).json();
      setMessage('Capacidade de hoje: ' + row.capacity + ' tarefas.');
    } catch { setMessage('Não foi possível salvar o check-in.'); }
    finally { setBusy(false); }
  }
  async function adjust() {
    setBusy(true);
    try {
      const row = await (await apiFetch('/api/routine/adjustment', { method: 'POST' })).json();
      setAction(row);
    } catch { setMessage('Salve o check-in e confira a conexão Notion.'); }
    finally { setBusy(false); }
  }
  async function push() {
    try {
      if (!('serviceWorker' in navigator) || !('PushManager' in window)) throw new Error();
      if (await Notification.requestPermission() !== 'granted') throw new Error();
      const { publicKey } = await (await apiFetch('/api/routine/push-key')).json();
      if (!publicKey) throw new Error();
      const registration = await navigator.serviceWorker.ready;
      const subscription = await registration.pushManager.getSubscription() ??
        await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: decodeKey(publicKey) });
      await apiFetch('/api/routine/push-subscription', { method: 'POST',
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(subscription.toJSON()) });
      setMessage('Notificações ativadas.');
    } catch { setMessage('Confira permissão, suporte do navegador e configuração push.'); }
  }
  return <section className="connections">
    <h2>Rotina diária</h2>
    {['Sono', 'Humor', 'Disposição'].map((label, index) => <p key={label}>
      <label>{label} <select value={scores[index]} onChange={e => setScores(scores.map((v, i) => i === index ? Number(e.target.value) : v))}>
        {[1, 2, 3, 4, 5].map(n => <option key={n} value={n}>{n}</option>)}
      </select></label>
    </p>)}
    <button disabled={busy} onClick={() => void save()}>Salvar check-in</button>{' '}
    <button disabled={busy} onClick={() => void adjust()}>Propor ajuste no Notion</button>{' '}
    <button onClick={() => void push()}>Ativar notificações</button>
    <p role="status">{message}</p>
    {action && <div><h3>Prévia do ajuste</h3>
      {((action.payload as unknown as { changes: { title: string; from: string; to: string }[] }).changes ?? []).map((c, i) =>
        <p key={i}>{c.title} · {c.from} para {c.to}</p>)}
      <ActionCard key={action.id} action={action} />
    </div>}
  </section>;
}
