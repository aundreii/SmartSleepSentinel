import ModelInputs from './ModelInputs';
import ProfileFields, {fields} from './ProfileFields';
import Onboarding from './Onboarding';
import { useEffect, useState, type FormEvent } from 'react';

type Api = <T>(path: string, method?: string, body?: unknown) => Promise<T>;
type RecordRow = Record<string, string | number | null>;
export default function Records({ api }: { api: Api }) {
  const [answering, setAnswering] = useState(false);
  const [profile, setProfile] = useState<RecordRow | null>(null);
  const [assessments, setAssessments] = useState<RecordRow[]>([]);
  const [predictions, setPredictions] = useState<RecordRow[]>([]);
  const [error, setError] = useState(''), [notice, setNotice] = useState(''), [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    Promise.all([api<RecordRow>('/profile'), api<RecordRow[]>('/assessments'), api<RecordRow[]>('/predictions')])
      .then(([p,a,r]) => { if (active) { setProfile(p); setAssessments(a); setPredictions(r); } })
      .catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, []);
  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setNotice('');
    const form = new FormData(event.currentTarget);
    const body = Object.fromEntries(fields.map(([key,,type]) => {
      const value = String(form.get(key) || '');
      return [key, type === 'number' ? value === '' ? null : Number(value) : type === 'date' ? value || null : value];
    }));
    try { const saved = await api<RecordRow>('/profile', 'PUT', profile?.baseline_completed_at?{work_schedule:String(form.get('work_schedule')||'[]')}:{...body,baseline_confirmed:true}); setProfile(saved); setNotice('Profile saved to your workbook.'); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  if (answering) return <Onboarding api={api} optional onComplete={async () => { setAssessments(await api<RecordRow[]>('/assessments')); setAnswering(false); setNotice('ESS and ISI answers and scores saved.'); }}/>;
  return <div className="records-panel profile-assessments-page">
    {error && <div className="error" role="alert">{error}</div>}
    {notice && <p role="status">{notice}</p>}
    <section className="card">
      <h2>Baseline profile</h2>
      {!profile ? <p>Loading profile...</p> : <form className="form" onSubmit={saveProfile}>
        <ProfileFields profile={profile} locked={!!profile.baseline_completed_at}/>
        {!profile.baseline_completed_at&&<label className="baseline-confirm"><input type="checkbox" required/> I have reviewed my baseline answers.</label>}<button className="primary-btn" disabled={busy}>{profile.baseline_completed_at?"Save work schedule":"Save profile"}</button>
      </form>}
    </section>
    {profile && <ModelInputs key={String(profile.baseline_completed_at??"initial")} api={api}/>}
    <section className="card"><h2>Assessment records</h2><button className="primary-btn" onClick={() => setAnswering(true)}>Answer ESS and ISI questionnaires</button>
      
      <div className="table-wrap"><table><thead><tr><th>Date</th><th>Period</th><th>ISI</th><th>ESS</th><th>Chronotype</th><th>Remarks</th></tr></thead>
      <tbody>{assessments.map(r => <tr key={r.assessment_id}><td>{r.assessment_date}</td><td>{r.assessment_period_start} to {r.assessment_period_end}</td><td>{r.isi_score ?? '-'}</td><td>{r.ess_score ?? '-'}</td><td>{r.chronotype_score ?? '-'}</td><td>{r.remarks}</td></tr>)}</tbody></table></div>
    </section>
    <section className="card"><h2>Saved model results</h2>
      
      {predictions.length ? <div className="table-wrap"><table><thead><tr><th>Date</th><th>Logged days</th><th>Experimental label</th><th>Model probabilities</th><th>ESS / ISI support</th></tr></thead>
      <tbody>{predictions.map(r => <tr key={r.prediction_id}><td>{String(r.prediction_date).slice(0,10)}</td><td>{r.diary_log_count ?? "Uploaded dataset"}</td><td>{r.predicted_class}</td><td>{[["Healthy","healthy_probability"],["Insomnia","insomnia_probability"],["Hypersomnia risk","hypersomnia_risk_probability"],["Circadian risk","circadian_risk_probability"]].map(([label,key])=><div key={key}>{label}: {r[key]==null?"Not available":(Number(r[key])*100).toFixed(1)+"%"}</div>)}</td><td>{r.ess_score ?? '-'} / {r.isi_score ?? '-'}</td></tr>)}</tbody></table></div> : null}
    </section>
  </div>;
}
