import {useState, type FormEvent} from 'react';

type Api = <T>(path: string, method?: string, body?: unknown) => Promise<T>;

export default function AccountRecovery({api, token}: {api: Api; token: string | null}) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setMessage('');
    setError('');
    if (token && form.get('password') !== form.get('confirm')) {
      setError('The passwords do not match.');
      return;
    }
    setBusy(true);
    try {
      if (token) {
        await api('/auth/reset-password', 'POST', {token, password: form.get('password')});
        setMessage('Your password was reset. Sign in with your new password.');
      } else {
        const response = await api<{message: string}>('/auth/recovery', 'POST', {email: form.get('email')});
        setMessage(response.message);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return <>
    {message ? <p role="status">{message}</p> : <form className="form" onSubmit={submit}>
      {token ? <>
        <label>New password<input type="password" name="password" autoComplete="new-password" required minLength={12} maxLength={128}/></label>
        <label>Confirm new password<input type="password" name="confirm" autoComplete="new-password" required minLength={12} maxLength={128}/></label>
      </> : <label>Account email<input type="email" name="email" autoComplete="email" required/></label>}
      {error && <p className="error" role="alert">{error}</p>}
      <button className="primary-btn full" disabled={busy}>{token ? 'Save new password' : 'Send reset link'}</button>
    </form>}
    {message && token && <button className="primary-btn full" onClick={() => { window.location.hash = 'home'; window.location.reload(); }}>Return to sign-in</button>}
  </>;
}
