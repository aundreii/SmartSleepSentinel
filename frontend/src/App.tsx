import WeeklyTracker, {type Monitoring} from './WeeklyTracker';
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Activity, ArrowRight, CalendarDays, Check, ChevronRight, ClipboardList, Clock3, Eye, EyeOff, Heart, LayoutDashboard, LogOut, Menu, Moon, Plus, Search, Send, ShieldCheck, Sparkles, Sun, Users, X } from 'lucide-react';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import Landing from './Landing';
import AccountRecovery from './AccountRecovery';
import {ConsentFields, NoticeText, PrivacyRequests, type Notice} from './Privacy';
import './privacy.css';
import Records from './Records';
import Predictions from './Predictions';
import SpecialistReport from './SpecialistReport';
import Onboarding from './Onboarding';
import Analysis, { type ModelResult, type ModelStatus } from './Analysis';

const isCareRole = (role: string) => role === 'admin' || role === 'staff';

type User = { id: number; name: string; email: string; role: string; assessment_required: boolean; privacy_required: boolean; email_verification_required: boolean; verification_email_sent?: boolean };
export type Log = { ess_score?: number | null; isi_score?: number | null; assessment_date?: string | null; screen_time_before_bed_minutes?: number | null; stress_level?: number | null; alcohol_intake_servings?: number | null; physical_activity_minutes?: number | null; id?: number; date: string; bedtime: string; wake_time: string; latency: number; awakenings: number; quality: number; sleepiness: number; naps: number; caffeine: number; notes: string; duration: number };
type Report = { id: number; user_id: number; name: string; submitted: string; period: number; status: string; snapshot: Log[] };
type Patient = User & { logs: Log[]; log_count: number };
const localDate = (d = new Date()) => new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Manila',year:'numeric',month:'2-digit',day:'2-digit'}).format(d);
const dayBefore = (days: number) => { const d = new Date(); d.setDate(d.getDate() - days); return localDate(d); };
const dateLabel = (date: string, short = false) => new Date(date + 'T12:00:00').toLocaleDateString('en-US', { month: short ? 'short' : 'long', day: 'numeric' });
const hours = (n: number) => `${Math.floor(n)}h ${Math.round((n % 1) * 60)}m`;
async function api<T>(path: string, method = 'GET', body?: unknown, onTotal?: (total: number) => void): Promise<T> {
  let response: Response;
  try {
    response = await fetch('/api' + path, { method, credentials: 'include', headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
  } catch {
    throw new Error('Cannot connect to the server. Make sure the backend is running, then try again.');
  }
  if (response.status === 428) window.dispatchEvent(new Event('assessment-required'));
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg || (response.status >= 500 ? 'The server is unavailable. Check that the backend is running and try again.' : 'The request could not be completed. Please try again.'));
  onTotal?.(Number(response.headers.get('X-Total-Count') || 0));
  return data;
}
function Brand() { return <div className="brand"><span className="brand-icon"><Moon size={23} fill="currentColor"/><span/></span><div>smart sleep<span>SENTINEL</span></div></div>; }
function Password({ label, name }: { label: string; name: string }) { const [visible, setVisible] = useState(false); return <label>{label}<span className="password-field"><input name={name} type={visible ? 'text' : 'password'} minLength={8} maxLength={128} required autoComplete={name === 'confirm' ? 'new-password' : 'current-password'}/><button type="button" aria-label={visible ? 'Hide password' : 'Show password'} onClick={() => setVisible(!visible)}>{visible ? <EyeOff size={19}/> : <Eye size={19}/>}</button></span></label>; }
function Modal({ title, children, close }: { title: string; children: ReactNode; close: () => void }) {
  const ref = useRef<HTMLElement>(null);
  const closeRef = useRef(close); closeRef.current = close;
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const focusable = () => Array.from(ref.current?.querySelectorAll<HTMLElement>('button:not(:disabled), input:not([type=hidden]):not(:disabled), select:not(:disabled), textarea:not(:disabled), summary, [tabindex="0"]') || []);
    if (!ref.current?.contains(document.activeElement)) focusable()[0]?.focus();
    const fn = (e: KeyboardEvent) => {
      if (e.key === 'Escape') closeRef.current();
      if (e.key === 'Tab') { const elements = focusable(); const first = elements[0], last = elements[elements.length - 1]; if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); } else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); } }
    };
    document.addEventListener('keydown', fn); const prior = document.body.style.overflow; document.body.style.overflow = 'hidden';
    return () => { document.removeEventListener('keydown', fn); document.body.style.overflow = prior; previous?.focus(); };
  }, []);
  return <div className="modal-backdrop" onClick={close}><section ref={ref} className="modal" role="dialog" aria-modal="true" aria-label={title} onClick={e => e.stopPropagation()}><div className="modal-title"><h2>{title}</h2><button className="icon-btn" aria-label="Close dialog" onClick={close}><X/></button></div>{children}</section></div>;
}

export default function App() {
  const [user, setUser] = useState<User | null>(null), [sessionLoading, setSessionLoading] = useState(true), [logs, setLogs] = useState<Log[]>([]), [reports, setReports] = useState<Report[]>([]), [patients, setPatients] = useState<Patient[]>([]);
  useEffect(() => {
    if (!user || isCareRole(user.role) || user.email_verification_required) return;
    const requireAssessment = () => setUser(previous => previous ? {...previous, assessment_required:true} : previous);
    const check = () => api<User>('/auth/me').then(account => {
      if (account.email_verification_required) {
        setUser(previous => previous?.id === account.id ? account : previous);
      } else if (account.assessment_required && !user.assessment_required && !user.privacy_required) {
        requireAssessment();
      }
    }).catch(() => {});
    window.addEventListener('assessment-required', requireAssessment);
    window.addEventListener('focus', check);
    const timer = setInterval(check, 60000);
    return () => {clearInterval(timer);window.removeEventListener('assessment-required', requireAssessment);window.removeEventListener('focus',check);};
  }, [user?.id,user?.email_verification_required,user?.privacy_required,user?.assessment_required]);
  const [resetToken, setResetToken] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get('reset-password'));
  const [recoveryMode, setRecoveryMode] = useState<'forgot' | 'change' | null>(null);
  useEffect(() => {
    function readResetLink() {
      const token = new URLSearchParams(window.location.hash.slice(1)).get('reset-password');
      if (!token) return;
      setResetToken(token);
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    }
    readResetLink();
    window.addEventListener('hashchange', readResetLink);
    return () => window.removeEventListener('hashchange', readResetLink);
  }, []);

  const [verificationToken, setVerificationToken] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get('verify-email'));
  const [verificationMessage, setVerificationMessage] = useState('');
  useEffect(() => {
    function readVerificationLink() {
      const token = new URLSearchParams(window.location.hash.slice(1)).get('verify-email');
      if (!token) return;
      setVerificationToken(token);
      setVerificationMessage('');
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    }
    readVerificationLink();
    window.addEventListener('hashchange', readVerificationLink);
    return () => window.removeEventListener('hashchange', readVerificationLink);
  }, []);

  async function verifyEmail() {
    if (!verificationToken) return;
    setBusy(true);
    setVerificationMessage('');
    try {
      const account = await api<User>('/auth/verify-email', 'POST', {token: verificationToken});
      setVerificationToken(null);
      setUser(account);
      returnDashboard();
      await refresh(account);
    } catch (err) {
      setVerificationMessage((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function resendVerification() {
    setBusy(true);
    setVerificationMessage('');
    try {
      await api('/auth/resend-verification', 'POST');
      setUser(account => account && {...account, verification_email_sent: true});
      setVerificationToken(null);
      setVerificationMessage('A new verification email was sent. Check your inbox and spam folder.');
    } catch (err) {
      setVerificationMessage((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const [privacyNotice, setPrivacyNotice] = useState<Notice | null>(null);
  const [privacyError, setPrivacyError] = useState('');
  const [privacyDialog, setPrivacyDialog] = useState(false);
  const [signupConsentVersion, setSignupConsentVersion] = useState<string | null>(null);
  function loadPrivacyNotice() {
    setPrivacyError('');
    void api<Notice>('/privacy/notice').then(setPrivacyNotice).catch(err => setPrivacyError(err.message));
  }
  useEffect(loadPrivacyNotice, []);
  const noticeContent = privacyNotice ? <NoticeText notice={privacyNotice}/> : privacyError
    ? <div role="alert">{privacyError} <button type="button" className="privacy-notice-toggle" onClick={loadPrivacyNotice}>Retry</button></div>
    : <p role="status">Loading privacy notice?</p>;

  async function acceptPrivacy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const account = await api<User>('/privacy/consent', 'PUT', {
        notice_version: form.get('notice_version'), health_consent: form.has('health_consent'),
      });
      setUser(account);
      await refresh(account);
    } catch (err) {
      setError((err as Error).message);
      loadPrivacyNotice();
    } finally {
      setBusy(false);
    }
  }

  const [confirmLogout,setConfirmLogout]=useState(false),[loggingOut,setLoggingOut]=useState(false),[logoutError,setLogoutError]=useState('');
  const [page, setPage] = useState('Overview'), [period, setPeriod] = useState(14), [auth, setAuth] = useState<'login' | 'register' | 'admin' | null>(null), [editing, setEditing] = useState<Log | null>(null), [reportDetail, setReportDetail] = useState<Report | null>(null), [menu, setMenu] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState(''), [busy, setBusy] = useState(false), [search, setSearch] = useState(''), [selected, setSelected] = useState<Patient | null>(null);
  const [userPage, setUserPage] = useState(0), [reportPage, setReportPage] = useState(0), [logPage, setLogPage] = useState(0), [userTotal, setUserTotal] = useState(0), [reportTotal, setReportTotal] = useState(0);
  const [monitoring,setMonitoring]=useState<Monitoring|null>(null);
  const [assessment,setAssessment]=useState<{ess_score:number;isi_score:number}|null>(null);
  const [summary, setSummary] = useState({ users: 0, logs: 0, reports: 0, pending: 0 });
  const [showHome, setShowHome] = useState(Boolean(window.location.hash && window.location.hash !== '#dashboard'));
  useEffect(() => { const sync = () => setShowHome(Boolean(window.location.hash && window.location.hash !== '#dashboard')); window.addEventListener('hashchange', sync); return () => window.removeEventListener('hashchange', sync); }, []);
  function returnDashboard() { setShowHome(false); navigate('Overview'); window.location.hash = 'dashboard'; window.scrollTo(0, 0); }
  const [metric, setMetric] = useState<'duration' | 'quality' | 'bedtime'>('duration');
  const activeUser = user || { id: 0, name: '', email: '', role: 'user' }, isAdmin = isCareRole(activeUser.role), isSuperAdmin = activeUser.role === 'admin';
  async function refresh(account: User) {
    if (account.email_verification_required || account.privacy_required || account.assessment_required) return;
    const [l, r] = await Promise.all([isCareRole(account.role) ? Promise.resolve([]) : api<Log[]>('/logs'), api<Report[]>(`/reports?limit=20&offset=${reportPage * 20}`, 'GET', undefined, setReportTotal)]);
    setLogs(l); setReports(r);
    if(!isCareRole(account.role)){setMonitoring(await api<Monitoring>('/monitoring')); const setup=await api<{assessment:{ess_score:number;isi_score:number}|null}>('/onboarding');setAssessment(setup.assessment);}
    if (isCareRole(account.role)) setSummary(await api<typeof summary>('/admin/summary'));
  }
  useEffect(()=>{if(!user||isCareRole(user.role)||user.email_verification_required||user.privacy_required||user.assessment_required)return;const timer=setInterval(()=>{api<Monitoring>('/monitoring').then(setMonitoring).catch(()=>{});},60000);return()=>clearInterval(timer);},[user?.id,user?.email_verification_required,user?.privacy_required,user?.assessment_required]);
  useEffect(() => {
    if (!user || !isCareRole(user.role)) return;
    let active = true;
    const timer = setTimeout(() => {
      api<Patient[]>(`/admin/users?limit=20&offset=${userPage * 20}&search=${encodeURIComponent(search)}`, 'GET', undefined, total => { if (active) setUserTotal(total); })
        .then(rows => { if (active) setPatients(rows); }).catch(e => { if (active) setError(e.message); });
    }, 250);
    return () => { active = false; clearTimeout(timer); };
  }, [user?.id, userPage, search]);
  useEffect(() => {
    if (!user || user.email_verification_required || user.privacy_required || user.assessment_required) return;
    let active = true;
    api<Report[]>(`/reports?limit=20&offset=${reportPage * 20}`, 'GET', undefined, total => { if (active) setReportTotal(total); })
      .then(rows => { if (active) setReports(rows); }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [user?.id, user?.email_verification_required, user?.privacy_required, user?.assessment_required, reportPage]);
  async function openPatient(patient: Patient) {
    setBusy(true); setError('');
    try { setSelected({ ...patient, logs: await api<Log[]>(`/admin/users/${patient.id}/logs`) }); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  useEffect(() => {
    let cancelled = false;
    api<User>('/auth/me').then(async account => {
      if (cancelled) return;
      setUser(account);
      try { await refresh(account); } catch (e) { if (!cancelled) setError((e as Error).message); }
    }).catch(() => {}).finally(() => { if (!cancelled) setSessionLoading(false); });
    return () => { cancelled = true; };
  }, []);
  useEffect(() => { if (!notice) return; const timer = setTimeout(() => setNotice(''), 5000); return () => clearTimeout(timer); }, [notice]);
  const visibleLogs = (isAdmin && selected ? selected.logs : logs).filter(l => l.date >= dayBefore(period - 1));
  const avg = visibleLogs.length ? visibleLogs.reduce((sum, l) => sum + l.duration, 0) / visibleLogs.length : 0;
  const quality = visibleLogs.length ? visibleLogs.reduce((sum, l) => sum + l.quality, 0) / visibleLogs.length : 0;
  const latest = logs[0];
  function navigate(next: string) { if (next === 'Overview') setReportPage(0); setLogPage(0); setPage(next); setMenu(false); setSelected(null); setError(''); }
  function newLog() { if (!user) { setAuth('login'); return; } setEditing(logs.find(l => l.date === localDate()) || { date: localDate(), bedtime: '22:30', wake_time: '06:30', latency: 15, awakenings: 0, quality: 3, sleepiness: 3, naps: 0, caffeine: 0, notes: '', duration: 0 }); }
  const signupNeedsConsent = auth === 'register' && (!privacyNotice || signupConsentVersion !== privacyNotice.version);

  function beginSignup() {
    setSignupConsentVersion(null);
    setError('');
    setAuth('register');
  }

  function closeAuth() {
    setAuth(null);
    setSignupConsentVersion(null);
    setError('');
  }

  function acceptSignupPrivacy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (privacyNotice && form.has('health_consent') && form.get('notice_version') === privacyNotice.version) {
      setSignupConsentVersion(privacyNotice.version);
    }
  }

  async function authenticate(e: FormEvent<HTMLFormElement>) { e.preventDefault(); setError(''); const form = new FormData(e.currentTarget); if (auth === 'register' && form.get('password') !== form.get('confirm')) { setError('Your passwords do not match.'); return; } const payload = Object.fromEntries(form);
    if (auth === 'register') {
      if (signupNeedsConsent || !signupConsentVersion) return;
      const givenName = String(form.get('given_name') ?? '').trim();
      const surname = String(form.get('surname') ?? '').trim();
      const name = givenName + ' ' + surname;
      if (!givenName || !surname || name.length > 100) {
        setError('Enter your surname and given name, using 100 characters or fewer in total.');
        return;
      }
      payload.name = name;
      delete payload.given_name;
      delete payload.surname;
      delete payload.confirm;
    }
    setBusy(true); try { const account = await api<User>(auth === 'register' ? '/auth/register' : '/auth/login', 'POST', {...payload, ...(auth === 'register' ? {notice_version: signupConsentVersion, health_consent: true} : {})}); if (auth === 'admin' && !isCareRole(account.role)) { await api('/auth/logout', 'POST'); throw new Error('This account cannot use this sign-in.'); } setUser(account); setShowHome(false); window.location.hash = 'dashboard'; closeAuth(); setPage('Overview'); setUserPage(0); setReportPage(0); setSearch(''); setLogs([]); setReports([]); await refresh(account); } catch (e) { setError((e as Error).message); if (auth === 'register') loadPrivacyNotice(); } finally { setBusy(false); } }
  async function saveLog(e: FormEvent<HTMLFormElement>) { e.preventDefault(); setBusy(true); setError(''); const values = Object.fromEntries(new FormData(e.currentTarget)); const payload = { ...values, ...Object.fromEntries(['latency', 'awakenings', 'quality', 'sleepiness', 'naps', 'caffeine'].map(k => [k, Number(values[k])])), ...Object.fromEntries(['screen_time_before_bed_minutes', 'stress_level', 'alcohol_intake_servings', 'physical_activity_minutes'].map(k => [k, values[k] === '' ? null : Number(values[k])])) }; try { const saved=await api<{prediction_status?:{message:string}}>('/logs', 'PUT', payload); await refresh(user!); setEditing(null); setNotice('Your sleep log has been saved. '+(saved.prediction_status?.message??'')); } catch (e) { setError((e as Error).message); } finally { setBusy(false); } }
  async function submitReport() { if (!user) { setAuth('login'); return; } setBusy(true); try { await api('/reports', 'POST', { period }); await refresh(user!); setNotice('Your report is now available to the Super Admin.'); } catch (e) { setError((e as Error).message); } finally { setBusy(false); } }
  function logout(){setLogoutError('');setConfirmLogout(true);}
  function clearSignedInWorkspace() {
    setConfirmLogout(false);
    setUser(null);
    setShowHome(true);
    window.location.hash = 'home';
    setLogs([]);
    setNotice('');
    setError('');
    setMenu(false);
    setReports([]);
    setPatients([]);
    setSelected(null);
    setPage('Overview');
  }
  async function confirmSignOut() {
    if (loggingOut) return;
    setLoggingOut(true);
    setLogoutError('');
    try {
      await api('/auth/logout', 'POST');
      clearSignedInWorkspace();
    } catch {
      setLogoutError('Could not log out. Please try again.');
    } finally {
      setLoggingOut(false);
    }
  }
  const chart = [...visibleLogs].reverse().map(l => ({ ...l, label: dateLabel(l.date, true), bedtimeHour: Number(l.bedtime.slice(0, 2)) + Number(l.bedtime.slice(3)) / 60 + (Number(l.bedtime.slice(0, 2)) < 12 ? 24 : 0) }));
  const periodControl = <div className="segmented">{[[1, 'Daily'], [14, '14 Days'], [30, 'Monthly']].map(([value, label]) => <button key={value} className={period === value ? 'active' : ''} onClick={() => { setPeriod(Number(value)); setLogPage(0); }}>{label}</button>)}</div>;
  const stats = <div className="stats-grid"><Stat icon={<Moon/>} label="Average sleep" value={visibleLogs.length ? hours(avg) : '—'} note="Estimated from your sleep logs" color="teal"/><Stat icon={<Heart/>} label="Sleep quality" value={visibleLogs.length ? quality.toFixed(1) : '—'} unit="/ 5" note="Your personal sleep rating" color="purple"/><Stat icon={<Clock3/>} label="Average bedtime" value={visibleLogs.length ? averageBedtime(visibleLogs) : '—'} note="A little consistency goes a long way" color="orange"/><Stat icon={<CalendarDays/>} label={isAdmin?"Nights in date range":"Valid logs for prediction"} value={isAdmin?String(visibleLogs.length):monitoring?String(monitoring.valid_log_count):'?'} unit={isAdmin?`/ ${period}`:monitoring?`/ ${monitoring.valid_log_count<=14?14:30}`:undefined} note={isAdmin?"Within the selected calendar period":!monitoring?"Loading prediction progress...":monitoring.awaiting_restart?"Period reset; your next log starts again":monitoring.valid_log_count>=30?"30-log milestone reached":monitoring.valid_log_count===14?"14-log minimum reached; next milestone: 30":monitoring.valid_log_count>14?"Progress toward the 30-log prediction":"Non-consecutive logs in your active period"} color="blue"/></div>;
  const chartCard = <section className="card chart-card"><div className="card-heading"><div><h2>Your sleep, over time</h2><p>A little awareness. A better understanding of you.</p></div><span className="legend"><i/> {metric === 'duration' ? 'Sleep duration' : metric === 'quality' ? 'Sleep quality' : 'Bedtime'}</span></div><div className="chart-controls segmented">{(['duration', 'quality', 'bedtime'] as const).map(value => <button key={value} className={metric === value ? 'active' : ''} onClick={() => setMetric(value)}>{value === 'duration' ? 'Duration' : value === 'quality' ? 'Quality' : 'Bedtime'}</button>)}</div>{chart.length ? <div className="chart"><ResponsiveContainer width="100%" height="100%"><AreaChart data={chart} margin={{ top: 15, right: 8, left: -25, bottom: 0 }}><defs><linearGradient id="sleepGradient" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#68aaa2" stopOpacity={0.28}/><stop offset="100%" stopColor="#68aaa2" stopOpacity={0.01}/></linearGradient></defs><CartesianGrid strokeDasharray="4 5" vertical={false} stroke="#e9edeb"/><XAxis dataKey="label" tickLine={false} axisLine={false} minTickGap={32} tick={{ fill: '#66776b', fontSize: 13 }}/><YAxis domain={metric === 'quality' ? [1, 5] : metric === 'bedtime' ? [12, 36] : [0, (max: number) => Math.max(12, max)]} ticks={metric === 'quality' ? [1, 2, 3, 4, 5] : metric === 'bedtime' ? [12, 18, 24, 30, 36] : [0, 3, 6, 9, 12]} tickFormatter={v => metric === 'quality' ? `${v}/5` : metric === 'bedtime' ? clockTime(v) : `${v}h`} tickLine={false} axisLine={false} tick={{ fill: '#66776b', fontSize: 13 }}/><Tooltip formatter={(value: number) => [metric === 'duration' ? hours(value) : metric === 'quality' ? `${value}/5` : clockTime(value), metric === 'duration' ? 'Sleep' : metric === 'quality' ? 'Quality' : 'Bedtime']} contentStyle={{ borderRadius: 12, border: '1px solid #e5ebe7' }}/><Area isAnimationActive={false} type="monotone" dataKey={metric === 'bedtime' ? 'bedtimeHour' : metric} stroke="#568e86" strokeWidth={3} fill="url(#sleepGradient)" dot={chart.length === 1 ? { r: 5 } : false} activeDot={{ r: 5, stroke: '#fff', strokeWidth: 3 }}/></AreaChart></ResponsiveContainer></div> : <Empty title="Your story starts with one night" text="Add your first sleep log to see your trends here."/>}<div className="chart-footer"><span><Sparkles size={15}/> Small observations can reveal meaningful patterns.</span><span>Self-reported data</span></div></section>;
  const monitoringLogs=monitoring?.active_logs??logs;
  const tableLogs=isAdmin?visibleLogs:monitoringLogs;
  const pagedTableLogs=tableLogs.slice(logPage*10,logPage*10+10), hasNotes=tableLogs.some(log=>log.notes?.trim());
  const logTable = <section className="card log-card"><div className="card-heading"><div><h2>{isAdmin ? `${selected?.name || 'User'}’s sleep history` : 'Active monitoring logs'}</h2><p>{isAdmin?"Logs within the selected calendar range.":"Showing up to 10 logs at a time from your active prediction period."}</p></div>{page === 'Overview' && <button className="text-btn" onClick={() => navigate('Sleep history')}>View all <ArrowRight size={15}/></button>}</div>{tableLogs.length ? <><div className="table-wrap"><table><thead><tr><th>Date</th><th>Sleep window</th><th>Duration</th><th>Quality</th>{hasNotes&&<th>Notes</th>}<th/></tr></thead><tbody>{pagedTableLogs.map(log => <tr key={log.date}><td><span className="date-cell"><CalendarDays size={16}/>{dateLabel(log.date, true)}</span></td><td>{log.bedtime} <span className="muted">—</span> {log.wake_time}</td><td><strong>{hours(log.duration)}</strong></td><td><span className={`quality q${log.quality}`}>{['', 'Poor', 'Fair', 'Okay', 'Good', 'Great'][log.quality]} <span>· {log.quality}/5</span></span></td>{hasNotes&&<td className="note-cell">{log.notes}</td>}<td>{!isAdmin && log.date===localDate() && <button className="text-btn" onClick={() => setEditing(log)}>Edit</button>}</td></tr>)}</tbody></table></div><Pagination page={logPage} total={tableLogs.length} change={setLogPage}/></> : <Empty title="No sleep logs yet" text="Your entries will appear here once you start tracking."/>}</section>;
  return <div className="app-shell">{sessionLoading ? <div className="session-loading" role="status"><Brand/><p>Getting things ready...</p></div> : (verificationToken || user?.email_verification_required) ? <section className="card privacy-gate">
    <Brand/>
    <h1>{!verificationToken && user?.verification_email_sent ? 'Check your email' : 'Verify your email'}</h1>
    {user ? <>
      {user.email_verification_required ? <p>{user.verification_email_sent === false
        ? <>We could not send a verification email to <strong>{user.email}</strong>. Try sending a new link in a minute.</>
        : user.verification_email_sent
          ? <>Look for a verification link at <strong>{user.email}</strong>. Open it, then confirm here. Check your spam folder if it has not arrived.</>
          : <>Send a verification link to <strong>{user.email}</strong> to continue. If you already have a link, you can open it now.</>}</p>
        : <p>This account is already verified. If the link is for another account, sign out and sign in with that account.</p>}
      <div className="privacy-gate-actions">
        {verificationToken && user.email_verification_required && <button className="primary-btn" disabled={busy} onClick={verifyEmail}>Verify email</button>}
        {user.email_verification_required && <button className="outline-btn" disabled={busy} onClick={resendVerification}>Send verification link</button>}
        {!user.email_verification_required && <button className="primary-btn" onClick={() => { setVerificationToken(null); returnDashboard(); }}>Continue to your account</button>}
        <button className="outline-btn" disabled={busy} onClick={logout}>Log out</button>
        {user.email_verification_required && <button className="outline-btn" onClick={() => setPrivacyDialog(true)}>Privacy and data rights</button>}
      </div>
    </> : <>
      <p>Sign in with the account you created to confirm this email address.</p>
      <div className="privacy-gate-actions">
        <button className="primary-btn" onClick={() => setAuth('login')}>Log In</button>
        <button className="outline-btn" onClick={() => setVerificationToken(null)}>Back to home</button>
      </div>
    </>}
    {verificationMessage && <p role="status">{verificationMessage}</p>}
  </section> : user?.privacy_required ? <section className="card privacy-gate">
    <Brand/><h1>Review your privacy choices</h1>
    <p>Review how the workspace uses your health and demographic information before continuing.</p>
    {noticeContent}
    {privacyNotice && <form className="form" onSubmit={acceptPrivacy}>
      <ConsentFields key={privacyNotice.version} notice={privacyNotice}/>
      {error && <p className="error" role="alert">{error}</p>}
      <button className="primary-btn" disabled={busy}>Consent and continue</button>
    </form>}
    <div className="privacy-gate-actions"><button className="outline-btn" onClick={logout}>Log out</button></div>
    <PrivacyRequests api={api}/>
  </section> : user?.assessment_required ? <><Onboarding api={api} onLogout={logout} onComplete={async () => { const account = await api<User>('/auth/me'); setUser(account); setShowHome(false); setPage('Overview'); await refresh(account); }}/><div className="privacy-gate"><button className="outline-btn" onClick={() => setPrivacyDialog(true)}>Privacy and data rights</button></div></> : !user || showHome ? <Landing brand={<Brand/>} onPrivacy={() => setPrivacyDialog(true)} onDashboard={user ? returnDashboard : undefined} onRegister={() => { if (user) { returnDashboard(); return; } beginSignup(); }} onLogin={() => { setAuth('login'); setError(''); }} onAdmin={() => { if (user) { returnDashboard(); return; } setAuth('admin'); setError(''); }}/> : <><aside className={`sidebar ${menu ? 'open' : ''}`}><a className="dashboard-brand" href="#home" aria-label="Smart Sleep Sentinel home" onClick={() => { setShowHome(true); setMenu(false); setError(''); window.scrollTo(0, 0); }}><Brand/></a><div className="workspace-label">{isAdmin ? 'CARE WORKSPACE' : 'YOUR WELLNESS SPACE'}</div><nav>{(isAdmin ? [['Overview', LayoutDashboard], ['Users', Users], ['Reports', ClipboardList], ...(isSuperAdmin ? [['Data analysis', Activity], ['Privacy requests', ShieldCheck]] : [])] : [['Overview', LayoutDashboard], ['Sleep history', Moon], ['Predictions', Activity], ['Specialist report', ClipboardList], ['Profile & assessments', ClipboardList], ['How it works', Heart]]).map(([label, Icon]) => <button key={String(label)} onClick={() => navigate(String(label))} className={page === label ? 'nav-item selected' : 'nav-item'}><Icon size={19}/>{String(label)}{label === 'Overview' && <span className="nav-dot"/>}</button>)}</nav><div className="sidebar-bottom"><div className="care-note"><span className="care-icon"><ShieldCheck size={22}/></span><h3>Your sleep. Your space.</h3><p>A thoughtful place to track your nights and share your progress.</p><span>Made with care <Heart size={12}/></span></div><button className="profile" onClick={() => navigate('Account')}><span className="avatar">{activeUser.name.split(' ').map(n => n[0]).slice(0, 2).join('')}</span><span><strong>{activeUser.name}</strong><small>{isSuperAdmin ? 'Super Admin' : isAdmin ? 'Care staff' : 'Personal account'}</small></span><ChevronRight size={17}/></button></div></aside>{menu && <div className="mobile-overlay" onClick={() => setMenu(false)}/>}
  <div className="main-shell"><header className="topbar"><div className="breadcrumb"><button className="icon-btn menu-btn" aria-label="Open menu" onClick={() => setMenu(true)}><Menu/></button><span>My workspace</span><ChevronRight size={14}/><strong>{page}</strong></div><div className="top-actions"><span className="today"><CalendarDays size={15}/>{new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}</span><button className="icon-btn" aria-label="Log out" onClick={logout}><LogOut size={18}/></button></div></header>
  <main>
  <div className="page-heading"><div><div className="eyebrow">{isAdmin ? 'A CLEARER PICTURE OF EVERY NIGHT' : 'REST WELL. LIVE WELL.'}</div><h1>{selected ? selected.name : page === 'Overview' ? isAdmin ? 'Care, with a clearer view.' : `A new day, ${activeUser.name.split(' ')[0]}.` : page === 'Sleep history' ? 'Every night has a story.' : page === 'Reports' ? 'Progress worth sharing.' : page === 'Specialist report' ? 'Your information for a sleep specialist.' : page === 'Predictions' ? 'Your sleep prediction outcomes.' : page === 'Data analysis' ? 'A clearer view of your data.' : page === 'Users' ? 'Your community of sleepers.' : page === 'Privacy requests' ? 'Privacy requests' : page === 'Account' ? 'Your personal space.' : 'Better awareness starts here.'}{page === 'Overview' && !isAdmin && <Sun className="heading-sun"/>}</h1><p>{isAdmin ? 'Keep sleep records and submitted reports in focus.' : 'Let’s make space for better sleep, one night at a time.'}</p></div>{!isAdmin && <button className="primary-btn" onClick={newLog}><Plus size={18}/> Log your sleep</button>}</div>
  {error && !auth && !editing && <div className="error" role="alert">{error}<button onClick={() => setError('')} aria-label="Dismiss error"><X size={16}/></button></div>}
  {page === 'Specialist report' && !isAdmin && <SpecialistReport api={api}/>}
  {page === 'Predictions' && !isAdmin && <Predictions api={api} onProfile={()=>navigate('Profile & assessments')}/>}
  {page === 'Overview' && !isAdmin && <section className="card"><h2>Your prediction outcomes</h2><p>Your 14-log and 30-log results have a dedicated space.</p><button className="primary-btn" onClick={()=>navigate('Predictions')}>View my predictions</button></section>}
  {page === 'Overview' && !isAdmin && <WeeklyTracker onPredict={async()=>{try{const result=await api<{message:string}>('/monitoring/predict','POST');setNotice(result.message);}catch(e){setError((e as Error).message);}}} monitoring={monitoring} logs={monitoringLogs} onSelect={date=>date===localDate()&&setEditing(monitoringLogs.find(log=>log.date===date)||{date,bedtime:'22:30',wake_time:'06:30',latency:15,awakenings:0,quality:3,sleepiness:3,naps:0,caffeine:0,notes:'',duration:0})}/>}
  {page === 'Overview' && !isAdmin && <section className="hero-card"><div className="hero-copy"><span className="pill"><span/> YOUR JOURNEY TO BETTER REST</span><h2>Good nights.<br/>Brighter tomorrows.</h2><p>Get to know your sleep. Discover your patterns.<br className="desktop-break"/> Take the next step toward a more rested you.</p><button onClick={newLog}>How did you sleep? <ArrowRight size={17}/></button></div><div className="night-art" aria-hidden="true"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="art-moon"/><span className="star s1">✦</span><span className="star s2">✧</span><span className="star s3">✦</span><span className="star s4">·</span><div className="hill hill-back"/><div className="hill hill-front"/><div className="floating-card"><span><Moon size={16}/></span><div>A little more rest.<small>A little more you.</small></div></div></div></section>}
  {(page === 'Overview' || page === 'Sleep history' || selected) && (!isAdmin || selected) && <><div className="section-toolbar"><h2>Your sleep at a glance <span>LAST {period === 1 ? 'DAY' : `${period} DAYS`}</span></h2>{periodControl}</div>{stats}<div className="insights-grid">{chartCard}<section className="card nightly-card"><div className="card-heading"><h2>A moment to reflect</h2><span className="soft-icon"><Moon size={17}/></span></div><div className="nightly-illustration"><Moon size={34}/><span>✦</span></div><h3>{latest ? 'Another night, a little more insight.' : 'How was your night?'}</h3><p>{latest ? 'Your sleep journal helps you notice what makes a difference to your rest.' : 'A quick check-in is all it takes to start understanding your sleep.'}</p><button className="outline-btn" onClick={isAdmin ? () => navigate('Users') : newLog}>{isAdmin ? 'Back to users' : 'Check in with yourself'}<ArrowRight size={15}/></button><div className="private-note"><ShieldCheck size={13}/> {isAdmin ? 'Authorized care workspace' : 'Visible to you and your Super Admin'}</div></section></div>{logTable}</>}
  {isAdmin && page === 'Overview' && !selected && <><div className="stats-grid"><Stat icon={<Users/>} label="Registered users" value={String(summary.users)} note="User accounts in your workspace" color="teal"/><Stat icon={<Moon/>} label="Sleep logs" value={String(summary.logs)} note="All recorded nights" color="purple"/><Stat icon={<ClipboardList/>} label="Submitted reports" value={String(summary.reports)} note="Daily, 14-day and monthly" color="orange"/><Stat icon={<Check/>} label="Awaiting review" value={String(summary.pending)} note="Reports ready for your attention" color="blue"/></div><section className="card"><div className="card-heading"><div><h2>Recent submissions</h2><p>A snapshot of your users’ sleep journeys.</p></div><button className="text-btn" onClick={() => navigate('Reports')}>All reports <ArrowRight size={15}/></button></div><ReportList reports={reports.slice(0, 5)} open={setReportDetail}/></section>{isSuperAdmin && <div className="model-note"><Activity size={21}/><div><strong>Ready for your next chapter</strong><p>Open Data analysis to explore the experimental model. These overview totals show recorded user data only.</p></div></div>}</>}
  {page === 'Users' && !selected && <section className="card"><div className="card-heading"><div><h2>User directory</h2><p>Open a profile to explore their sleep history.</p></div><label className="search"><Search size={17}/><input aria-label="Search users" value={search} onChange={e => { setSearch(e.target.value); setUserPage(0); }} placeholder="Search name or email"/></label></div><div className="patient-list">{patients.map(p => <button key={p.id} disabled={busy} onClick={() => openPatient(p)}><span className="avatar">{p.name[0]}</span><span><strong>{p.name}</strong><small>{p.email}</small></span><span className="patient-count">{p.log_count} nights logged</span><ChevronRight size={18}/></button>)}</div>{!patients.length && <Empty title="No users found" text="Registered users will appear here. Try another search if needed."/>}<Pagination page={userPage} total={userTotal} change={setUserPage}/></section>}
  {page === 'Reports' && <><section className="card report-intro"><div><span className="soft-icon"><ClipboardList/></span><h2>{isAdmin ? 'Sleep reports, in one place.' : 'Turn your nights into a clearer picture.'}</h2><p>{isAdmin ? 'Open a submitted snapshot, review the entries, and mark it as reviewed.' : 'Share a snapshot of your daily, 14-day, or monthly logs with your Super Admin. Your report includes the entries available in that period.'}</p></div>{!isAdmin && <div className="report-actions">{periodControl}<button className="primary-btn" disabled={busy} onClick={submitReport}><Send size={16}/> {busy ? 'Submitting…' : 'Submit report'}</button></div>}</section><section className="card"><div className="card-heading"><h2>{isAdmin ? 'All submitted reports' : 'Your submitted reports'}</h2><span className="count-badge">{reportTotal}</span></div><ReportList reports={reports} open={setReportDetail}/><Pagination page={reportPage} total={reportTotal} change={setReportPage}/></section></>}
  {page === 'How it works' && <><section className="hero-card info-hero"><div className="hero-copy"><span className="pill">YOUR SLEEP, BETTER UNDERSTOOD</span><h2>A calmer way to<br/>care for your rest.</h2><p>Smart Sleep Sentinel connects everyday observations<br/>with a clearer view of your sleep over time.</p><button onClick={beginSignup}>Create your account <ArrowRight size={17}/></button></div><Moon size={110} className="info-moon"/></section><div className="steps-grid">{[['01', 'Make yourself at home', 'Create your account and start your own private sleep journal.'], ['02', 'Check in each morning', 'Record your sleep times, how you feel, and anything worth remembering.'], ['03', 'See and share your patterns', 'Explore your trends and submit reports to your Super Admin.']].map(([n, title, text]) => <section className="card step" key={n}><span>{n}</span><h2>{title}</h2><p>{text}</p></section>)}</div><div className="model-note"><ShieldCheck/><p>This platform supports sleep tracking and conversations with your care team. It does not provide a diagnosis. Experimental model analysis is available separately to Super Admins.</p></div></>}
  {page === 'Data analysis' && isSuperAdmin && <Analysis readiness={user_id=>api('/admin/users/'+user_id+'/model-readiness')} predictSaved={user_id => api<ModelResult>('/admin/analysis/users/' + user_id + '/predict', 'POST')} predictWorkbook={(workbook_base64, user_id) => api<ModelResult>('/admin/analysis/workbook', 'POST', { workbook_base64, user_id })} users={patients} status={() => api<ModelStatus>('/admin/analysis/model')} predict={(csv_text, user_id) => api<ModelResult>('/admin/analysis/predict', 'POST', { csv_text, user_id })}/>}
  {(page === 'Profile & assessments' || page === 'Account') && !isAdmin && <Records api={api}/>}
  {page === 'Account' && <section className="card account-card"><span className="avatar large">{activeUser.name[0]}</span><h2>{activeUser.name}</h2><p>{activeUser.email}</p><span className="pill">{isSuperAdmin ? 'Super Admin' : isAdmin ? 'Care staff' : 'User account'}</span><p>Your sleep records and submitted reports are saved to your account.</p>{!isAdmin && <button type="button" className="outline-btn" onClick={() => setRecoveryMode('change')}>Change password</button>}<button className="outline-btn" onClick={logout}><LogOut size={16}/> Log out</button></section>}
  {page === 'Account' && !isAdmin && <section className="card"><h2>Optional sleep reports</h2><p>Submit a saved snapshot of your sleep logs for your Super Admin to review. Choose today, the last 14 calendar days, or the last 30 calendar days. Only available entries are included.</p><p>Later diary edits do not change a submitted snapshot. Reports are optional and do not trigger predictions.</p><button type="button" className="outline-btn" onClick={()=>navigate('Reports')}><ClipboardList size={16}/> Open reports</button></section>}

  {page === 'Account' && !isAdmin && <>
    <button className="outline-btn" onClick={() => setPrivacyDialog(true)}>Read the privacy notice</button>
    <PrivacyRequests api={api}/>
  </>}
  {page === 'Privacy requests' && isSuperAdmin && <PrivacyRequests api={api} admin/>}
  <footer><span><span className="footer-moon">☾</span> A little awareness today. A better-rested tomorrow.</span><span>Smart Sleep Sentinel <span>© {new Date().getFullYear()}</span></span></footer></main></div></>}
  {notice && <div className="toast" role="status"><Check size={18}/>{notice}</div>}
  {privacyDialog && <Modal title="Privacy notice" close={() => setPrivacyDialog(false)}>
    {noticeContent}
    {user && (user.email_verification_required || (!user.privacy_required && user.assessment_required)) && <PrivacyRequests api={api}/>}
  </Modal>}
  {(resetToken || recoveryMode) && <Modal
    title={resetToken ? 'Reset your password' : recoveryMode === 'change' ? 'Change password' : 'Recover your account'}
    close={() => { setResetToken(null); setRecoveryMode(null); }}
  >
    <AccountRecovery key={resetToken || recoveryMode} api={api} token={resetToken} onSignOut={clearSignedInWorkspace}
      accountEmail={recoveryMode === 'change' ? user?.email : undefined}/>
  </Modal>}
  {signupNeedsConsent && <Modal key="signup-privacy" title="Privacy notice" close={closeAuth}>
    {noticeContent}
    {privacyNotice && <form className="form" onSubmit={acceptSignupPrivacy}>
      <ConsentFields key={privacyNotice.version} notice={privacyNotice}/>
      <button className="primary-btn full">Agree and continue</button>
    </form>}
    <button className="admin-link" onClick={closeAuth}>Back to home</button>
  </Modal>}
  {auth && !signupNeedsConsent && !resetToken && !recoveryMode && <Modal key="auth" title={auth === 'register' ? 'Start your sleep journey' : auth === 'admin' ? 'Super Admin Log In' : 'Welcome back'} close={closeAuth}>
    <p className="modal-description">{auth === 'register' ? 'A small step toward understanding your nights.' : 'Your sleep workspace is right here.'}</p>
    <form onSubmit={authenticate} className="form">
      {auth === 'register' && <>
        <label>Surname<input name="surname" required maxLength={99} autoComplete="family-name" autoFocus/></label>
        <label>Given name<input name="given_name" required maxLength={99} autoComplete="given-name"/></label>
      </>}
      <label>Email address<input name="email" type="email" required autoComplete="email" placeholder="you@example.com" autoFocus={auth !== 'register'}/></label>
      <Password label="Password" name="password"/>
      {auth === 'admin' && <label>Authenticator code<input name="mfa_code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required/></label>}
      {auth === 'register' && <>
        <small className="muted">Use at least 8 characters.</small>
        <Password label="Confirm password" name="confirm"/>
      </>}
      {error && <div className="error" role="alert">{error}</div>}
      <button className="primary-btn full" disabled={busy}>{busy ? 'Please wait' : auth === 'register' ? 'Create account' : 'Log In'}<ArrowRight size={17}/></button>
    </form>
    {auth === 'login' && <button className="text-btn" onClick={() => { closeAuth(); setRecoveryMode('forgot'); }}>Forgot password?</button>}
    <div className="auth-switch">{auth === 'register' ? 'Already have an account?' : 'New to Smart Sleep Sentinel?'} <button onClick={() => {
      if (auth !== 'register') {
        beginSignup();
        return;
      }
      setSignupConsentVersion(null);
      setAuth('login');
      setError('');
    }}>{auth === 'register' ? 'Log In' : 'Create account'}</button></div>
    <button className="admin-link" onClick={closeAuth}>Back to home</button>
  </Modal>}
  {editing && <Modal title="Your nightly check-in" close={() => { setEditing(null); setError(''); }}><p className="modal-description">Use the date you woke up. Estimates are perfectly okay.</p><form className="form" onSubmit={saveLog}><div className="model-note"><div><strong>Questionnaire indicators</strong><p>ESS: {editing.ess_score ?? assessment?.ess_score ?? "Not available"}/24 ? ISI: {editing.isi_score ?? assessment?.isi_score ?? "Not available"}/28</p><p>Scores come from your completed ESS/ISI questionnaires and are saved with this diary entry. Update questionnaires in Profile &amp; assessments. ESS feeds the model; ISI supports review.</p></div></div><label>Wake-up date<input type="date" name="date" required min={localDate()} max={localDate()} readOnly value={editing.date}/></label><div className="form-grid"><label>Bedtime<input name="bedtime" type="time" required defaultValue={editing.bedtime}/></label><label>Wake-up time<input name="wake_time" type="time" required defaultValue={editing.wake_time}/></label><label>Minutes to fall asleep<input name="latency" type="number" step={1} min={0} max={600} required defaultValue={editing.latency}/></label><label>Nighttime awakenings<input name="awakenings" type="number" step={1} min={0} max={50} required defaultValue={editing.awakenings}/></label><label>Sleep quality<select name="quality" defaultValue={editing.quality}>{['Poor', 'Fair', 'Okay', 'Good', 'Great'].map((q, i) => <option key={q} value={i + 1}>{i + 1} — {q}</option>)}</select></label><label>Daytime sleepiness<select name="sleepiness" defaultValue={editing.sleepiness}>{['Very alert', 'Mostly alert', 'A little sleepy', 'Sleepy', 'Very sleepy'].map((q, i) => <option key={q} value={i + 1}>{i + 1} — {q}</option>)}</select></label><label>Nap duration (minutes)<input name="naps" type="number" step={1} min={0} max={600} required defaultValue={editing.naps}/></label><label>Caffeine (cups)<input name="caffeine" type="number" step={1} min={0} max={20} required defaultValue={editing.caffeine}/></label><label>Screen time before bed (minutes)<input name="screen_time_before_bed_minutes" type="number" min="0" max="1440" step="1" defaultValue={editing.screen_time_before_bed_minutes ?? ''}/></label><label>Stress level (0-10)<input name="stress_level" type="number" min="0" max="10" step="1" defaultValue={editing.stress_level ?? ''}/></label><label>Alcohol (servings)<input name="alcohol_intake_servings" type="number" min="0" max="100" step="1" defaultValue={editing.alcohol_intake_servings ?? ''}/></label><label>Physical activity (minutes)<input name="physical_activity_minutes" type="number" min="0" max="1440" step="1" defaultValue={editing.physical_activity_minutes ?? ''}/></label></div><label>Anything on your mind? <span className="muted">(optional)</span><textarea name="notes" maxLength={2000} rows={3} defaultValue={editing.notes} placeholder="A late coffee, a quiet evening, a vivid dream…"/></label><small className="muted">Saving an existing date updates that night’s entry. Estimated sleep excludes time to fall asleep; awakening duration is not measured.</small>{error && <div className="error" role="alert">{error}</div>}<button className="primary-btn full" disabled={busy}>{busy ? 'Saving…' : 'Save sleep log'}<Check size={17}/></button></form></Modal>}
  {reportDetail && <Modal title={`${reportDetail.period === 1 ? 'Daily' : reportDetail.period + '-day'} sleep report`} close={() => setReportDetail(null)}><p className="modal-description">{reportDetail.name} · Submitted {new Date(reportDetail.submitted).toLocaleDateString()} · {reportDetail.status}</p><div className="report-summary"><strong>{reportDetail.snapshot.length} nights recorded</strong><span>Average sleep: {hours(reportDetail.snapshot.reduce((n, l) => n + l.duration, 0) / reportDetail.snapshot.length)}</span></div><div className="snapshot-list">{reportDetail.snapshot.map(l => <div key={l.date}><strong>{dateLabel(l.date)}</strong><span>{l.bedtime}–{l.wake_time} · {hours(l.duration)} · Quality {l.quality}/5</span><small>Sleepiness {l.sleepiness}/5 · {l.awakenings} awakenings · {l.naps} min naps · {l.caffeine} cups caffeine</small>{l.notes && <p>{l.notes}</p>}</div>)}</div>{isAdmin && reportDetail.status !== 'Reviewed' && <button className="primary-btn full" disabled={busy} onClick={async () => { setBusy(true); try { const updated = await api<Report>(`/admin/reports/${reportDetail.id}/review`, 'PUT'); setReportDetail(updated); await refresh(user!); setNotice('Report marked as reviewed.'); } catch (e) { setError((e as Error).message); } finally { setBusy(false); } }}><Check size={17}/> Mark as reviewed</button>}</Modal>}
  {confirmLogout&&<Modal title="Log out of Smart Sleep Sentinel?" close={()=>{if(!loggingOut)setConfirmLogout(false);}}><p>Are you sure you want to log out?</p>{logoutError&&<p className="error" role="alert">{logoutError}</p>}<div style={{display:'flex',gap:12,justifyContent:'flex-end'}}><button className="outline-btn" disabled={loggingOut} onClick={()=>setConfirmLogout(false)}>Cancel</button><button className="primary-btn" disabled={loggingOut} onClick={confirmSignOut}>{loggingOut?'Logging out...':'Log out'}</button></div></Modal>}
  </div>;
}
function Stat({ icon, label, value, unit, note, color }: { icon: ReactNode; label: string; value: string; unit?: string; note: string; color: string }) { return <section className="card stat"><div className="stat-top"><span>{label}</span><span className={`stat-icon ${color}`}>{icon}</span></div><div className="stat-value">{value}<span>{unit}</span></div><p>{note}</p></section>; }
function Empty({ title, text }: { title: string; text: string }) { return <div className="empty"><Moon size={28}/><h3>{title}</h3><p>{text}</p></div>; }
function ReportList({ reports, open }: { reports: Report[]; open: (r: Report) => void }) { return reports.length ? <div className="report-list">{reports.map(r => <button key={r.id} onClick={() => open(r)}><span className="soft-icon"><ClipboardList size={20}/></span><span><strong>{r.period === 1 ? 'Daily' : r.period + '-day'} sleep report</strong><small>{r.name} · {new Date(r.submitted).toLocaleDateString()} · {r.snapshot.length} nights</small></span><span className={`quality ${r.status === 'Reviewed' ? 'q4' : 'q3'}`}>{r.status}</span><ChevronRight size={17}/></button>)}</div> : <Empty title="No reports just yet" text="Submitted sleep reports will be available here."/>; }
function averageBedtime(logs: Log[]) { const minutes = logs.map(l => { const n = Number(l.bedtime.slice(0, 2)) * 60 + Number(l.bedtime.slice(3)); return n < 720 ? n + 1440 : n; }); const mean = Math.round(minutes.reduce((a, b) => a + b, 0) / minutes.length) % 1440; return `${String(Math.floor(mean / 60)).padStart(2, '0')}:${String(mean % 60).padStart(2, '0')}`; }

function clockTime(value: number) { const total = Math.round(value * 60) % 1440; return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`; }

function Pagination({ page, total, change }: { page: number; total: number; change: (page: number) => void }) {
  return <div className="pagination"><button className="outline-btn" disabled={page === 0} onClick={() => change(page - 1)}>Previous</button><span>{total ? `${page * 20 + 1}-${Math.min((page + 1) * 20, total)} of ${total}` : 'No records'}</span><button className="outline-btn" disabled={(page + 1) * 20 >= total} onClick={() => change(page + 1)}>Next</button></div>;
}
