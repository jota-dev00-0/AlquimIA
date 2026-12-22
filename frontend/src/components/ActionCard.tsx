import { useEffect, useState } from 'react';
import { apiFetch } from '../api/client';
import { ptBR } from '../i18n/pt-BR';

export interface PendingAction {
  id: string;
  kind: string;
  message_id?: string;
  status: 'pending' | 'processing' | 'approved' | 'rejected' | 'failed';
  payload: { title: string; description?: string; status?: string; start?: string; end?: string;
    goals?: { title: string; description?: string; deadline?: string; progress: number; status: string;
      tasks: { title: string; date?: string; status: string; priority: string }[] }[] };
  result: { items?: { id: string; url: string; title?: string }[] };
  error_code?: string;
}

export function ActionCard({ action }: { action: PendingAction }) {
  const [current, setCurrent] = useState(action);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => setCurrent(action), [action]);
  useEffect(() => {
    if (current.status !== 'processing' && current.status !== 'pending') return;
    const timer = window.setInterval(() => {
      apiFetch(`/api/actions/${current.id}`).then(r => r.json()).then(setCurrent).catch(() => {});
    }, current.status === 'processing' ? 3000 : 15000);
    return () => window.clearInterval(timer);
  }, [current.id, current.status]);
  async function decide(decision: string) {
    setBusy(true); setError('');
    try {
      const response = await apiFetch(`/api/actions/${current.id}/${decision}`, { method: 'POST' });
      setCurrent(await response.json());
    } catch { setError(ptBR.error.network); }
    finally { setBusy(false); }
  }
  return <section className={`action-card action-card--${current.status}`} aria-busy={busy}>
    <h3>{current.payload.title}</h3>
    <p>{current.payload.description}</p>
    {current.payload.status && <p>{current.payload.status}</p>}
    {current.payload.start && <p>{ptBR.actions.start}: {current.payload.start}</p>}
    {current.payload.end && <p>{ptBR.actions.end}: {current.payload.end}</p>}
    {current.payload.goals && <ol>{current.payload.goals.map((goal, index) => <li key={index}>
      <h4>{goal.title}</h4><p>{goal.description}</p><p>{goal.status} · {ptBR.actions.progress}: {goal.progress}%</p>
      {goal.deadline && <p>{ptBR.actions.deadline}: {goal.deadline}</p>}
      <ul>{goal.tasks.map((task, i) => <li key={i}><strong>{task.title}</strong> · {task.status} · {ptBR.actions.priority}: {task.priority}{task.date && <span> · {ptBR.actions.date}: {task.date}</span>}</li>)}</ul>
    </li>)}</ol>}
    {['google_not_connected','google_auth_expired'].includes(current.error_code ?? '') && <p>{ptBR.actions.connectHelp} <a href="#connections" onClick={() => window.dispatchEvent(new HashChangeEvent('hashchange'))}>{ptBR.connections.title}</a></p>}
    <p role="status">{busy ? ptBR.actions.processing : ptBR.actions[current.status]}</p>
    {current.error_code && <p role="alert">{ptBR.actions.failedHelp}</p>}
    {error && <p role="alert">{error}</p>}
    {(current.status === 'pending' || current.status === 'failed') && <div className="action-card__buttons">
      <button disabled={busy} onClick={() => void decide('approve')}>{current.status === 'failed' ? ptBR.error.retry : ptBR.actions.approve}</button>
      {current.status === 'pending' && <button disabled={busy} onClick={() => void decide('reject')}>{ptBR.actions.reject}</button>}
    </div>}
    {current.status !== 'rejected' && current.result.items?.filter(item => /^https:\/\//.test(item.url)).map(item => <p key={item.id}><a href={item.url} target="_blank" rel="noopener noreferrer">{item.title ?? ptBR.actions.openItem}</a></p>)}
  </section>;
}
