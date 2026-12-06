import {useEffect, useState, type FormEvent} from 'react';

type Api = <T>(path: string, method?: string, body?: unknown) => Promise<T>;
export type Notice = {version: string; consent_text: string; sections: {title: string; text: string}[]};
type PrivacyRequest = {id: number; kind: keyof typeof kinds; status: string; details: string; created_at: string; account?: string};

const kinds = {access: 'Access or copy', correction: 'Correction', deletion: 'Deletion', withdrawal: 'Withdraw consent', objection: 'Object to processing'};
const statuses: Record<string, string> = {submitted: 'Submitted', in_review: 'In review', completed: 'Completed', declined: 'Declined'};

export function NoticeText({notice}: {notice: Notice}) {
  return <div className="privacy-notice">
    {notice.sections.map(({title, text}) => <section key={title}><h3>{title}</h3><p>{text}</p></section>)}
    <small>Notice version {notice.version}</small>
  </div>;
}

export function ConsentFields({notice}: {notice: Notice}) {
  return <>
    <input type="hidden" name="notice_version" value={notice.version}/>
    <label className="privacy-checkbox"><input type="checkbox" name="health_consent" required/>{notice.consent_text}</label>
  </>;
}

export function PrivacyRequests({api, admin = false}: {api: Api; admin?: boolean}) {
  const [requests, setRequests] = useState<PrivacyRequest[]>([]);
  const [error, setError] = useState('');
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const path = admin ? '/admin/privacy/requests' : '/privacy/requests';
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    api<PrivacyRequest[]>(admin ? path + '?offset=' + offset : path)
      .then(rows => {if (active) setRequests(rows);})
      .catch(err => {if (active) setError(err.message);})
      .finally(() => {if (active) setLoading(false);});
    return () => {active = false;};
  }, [api, admin, offset, path]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true);
    setError('');
    try {
      const request = await api<PrivacyRequest>(path, 'POST', Object.fromEntries(new FormData(form)));
      setRequests(rows => [request, ...rows]);
      form.reset();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function changeStatus(id: number, status: string) {
    setBusy(true);
    setError('');
    try {
      const updated = await api<PrivacyRequest>(path + '/' + id, 'PUT', {status});
      setRequests(rows => rows.map(row => row.id === id ? {...row, status: updated.status} : row));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return <section className="card privacy-card">
    <h2>{admin ? 'Privacy request queue' : 'Privacy and data rights'}</h2>
    {admin ? <p>Verify the requester and handle the request securely before updating its status. Contact the account holder with the outcome.</p> :
      <form className="form" onSubmit={submit}>
        <label>Request type<select name="kind">{Object.entries(kinds).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        <label>Details (optional)<textarea name="details" maxLength={2000} placeholder="Describe the records involved. Leave out passwords and medical details."/></label>
        <button className="outline-btn" disabled={busy || loading}>Submit privacy request</button>
      </form>}
    {error && <p className="error" role="alert">{error}</p>}
    {loading ? <p role="status">Loading requests…</p> : requests.length === 0 ? <p>No requests on this page.</p> :
      <ul className="privacy-request-list">{requests.map(request => <li key={request.id}>
        <strong>#{request.id} · {kinds[request.kind]}</strong>
        <p>{new Date(request.created_at).toLocaleDateString()} · {statuses[request.status]}{request.account && (' · ' + request.account)}</p>
        {request.details && <p className="privacy-details">{request.details}</p>}
        {admin && <label>Update request #{request.id}<select value={request.status} disabled={busy}
          onChange={event => void changeStatus(request.id, event.target.value)}>
          {Object.entries(statuses).map(([key, label]) => <option key={key} value={key} disabled={key === 'submitted'}>{label}</option>)}
        </select></label>}
      </li>)}</ul>}
    {admin && <div className="privacy-pagination">
      <button className="outline-btn" disabled={busy || loading || offset === 0} onClick={() => setOffset(offset - 50)}>Previous</button>
      <button className="outline-btn" disabled={busy || loading || requests.length < 50} onClick={() => setOffset(offset + 50)}>Next</button>
    </div>}
  </section>;
}
