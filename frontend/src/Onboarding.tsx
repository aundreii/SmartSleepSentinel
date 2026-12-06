import Baseline from './Baseline';
import ModelInputs from './ModelInputs';
import { useEffect, useState, type FormEvent } from 'react';
type Api = <T>(path: string, method?: string, body?: unknown) => Promise<T>;
type Schema = { version: string; source: string; ess: { title: string; instructions: string; questions: string[]; options: string[] }; isi: { title: string; instructions: string; questions: { text: string; options: string[] }[] } };
export default function Onboarding({ api, onComplete, onLogout, optional = false }: { api: Api; onComplete: () => Promise<void>; onLogout?: () => void; optional?: boolean }) {
  const [setup, setSetup] = useState<{baseline_required:boolean;questionnaire_required:boolean;prediction_questions_required:boolean;renewal_required:boolean;next_due_date:string|null}|null>(null);
  const [schema, setSchema] = useState<Schema | null>(null);
  const [ess, setEss] = useState<string[]>(Array(8).fill(''));
  const [isi, setIsi] = useState<string[]>(Array(7).fill(''));
  const [error, setError] = useState(''), [busy, setBusy] = useState(false);
  useEffect(() => { let active = true; api<Schema>('/onboarding/schema').then(s => { if(active) setSchema(s); }).catch(e => { if(active) setError(e.message); }); return () => { active = false; }; }, []);
  useEffect(() => { if (!optional) api<{baseline_required:boolean;questionnaire_required:boolean;prediction_questions_required:boolean;renewal_required:boolean;next_due_date:string|null}>('/onboarding').then(setSetup).catch(e=>setError(e.message)); }, []);
  const answered = [...ess, ...isi].filter(v => v !== '').length;
  async function submit(event: FormEvent) {
    event.preventDefault(); setError('');
    if (answered !== 15) { setError('Answer all 15 questions before continuing.'); return; }
    setBusy(true);
    try {
      await api('/onboarding', 'POST', { ess_answers: ess.map(Number), isi_answers: isi.map(Number) });
      if(optional){await onComplete();}else{const next=await api<{baseline_required:boolean;questionnaire_required:boolean;prediction_questions_required:boolean;renewal_required:boolean;next_due_date:string|null}>('/onboarding');setSetup(next);if(!next.prediction_questions_required)await onComplete();}
    } catch(e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  if (!optional && !setup) return <main className="questionnaire-page"><p>Loading required setup...</p>{error && <div role="alert">{error}</div>}</main>;
  if (!optional && setup?.baseline_required) return <main className="questionnaire-page"><section className="card questionnaire-card"><div className="setup-brand">Smart Sleep Sentinel <span>Step 1 of 3 / Baseline profile</span></div><h1>Before you start: your baseline profile</h1>{onLogout && <button className="outline-btn" onClick={onLogout}>Log out</button>}<Baseline api={api} onComplete={async () => { const next = await api<{baseline_required:boolean;questionnaire_required:boolean;prediction_questions_required:boolean;renewal_required:boolean;next_due_date:string|null}>('/onboarding'); setSetup(next); if (!next.baseline_required && !next.questionnaire_required && !next.prediction_questions_required) await onComplete(); }}/></section></main>;
  if(!optional && setup && !setup.baseline_required && !setup.questionnaire_required) return <main className="questionnaire-page"><section className="card questionnaire-card"><div className="setup-brand">Smart Sleep Sentinel <span>Step 3 of 3 / Morningness-Eveningness Questionnaire</span></div><h1>Before you start: Morningness-Eveningness Questionnaire</h1>{onLogout&&<button className="outline-btn" onClick={onLogout}>Log out</button>}<ModelInputs api={api} onComplete={onComplete}/></section></main>;
  return <main className="questionnaire-page"><section className="card questionnaire-card">
    <div className="setup-brand">Smart Sleep Sentinel <span>{optional ? "Sleep assessments" : setup?.renewal_required ? "Monthly sleep assessments" : "Step 2 of 3 / Sleep assessments"}</span></div><div className="card-heading"><h1>{optional ? 'Complete ESS and ISI' : setup?.renewal_required ? 'Your monthly ESS and ISI update is due' : 'Before you start: your sleep assessments'}</h1>{onLogout && <button className="outline-btn" onClick={onLogout}>Log out</button>}</div>
    <p>{optional ? 'Your answers will be saved as a new assessment.' : 'Please answer both questionnaires to unlock your sleep workspace.'} Select an answer for every situation; zero is a valid answer.</p>
    {setup?.renewal_required&&<p>Your next assessment was due on {setup.next_due_date}. Complete both questionnaires to continue. Your earlier answers remain saved.</p>}
    <p>These scores support review of your sleep information. They do not establish a diagnosis.</p>
    {error && <div className="error" role="alert">{error}</div>}
    {!schema ? <p role="status">Loading questionnaires...</p> : <form className="form" onSubmit={submit}>
      <fieldset><legend>{schema.ess.title}</legend><p>{schema.ess.instructions}</p>
        {schema.ess.questions.map((question,index) => <label className="questionnaire-item" key={index}>{index + 1}. {question}<select aria-label={`ESS question ${index + 1}: ${question}`} required value={ess[index]} onChange={e => setEss(ess.map((v,i) => i === index ? e.target.value : v))}><option value="">Choose your answer</option>{schema.ess.options.map((option,value) => <option value={value} key={value}>{option}</option>)}</select></label>)}
      </fieldset>
      <fieldset><legend>{schema.isi.title}</legend><p>{schema.isi.instructions}</p>
        {schema.isi.questions.map((question,index) => <label className="questionnaire-item" key={index}>{index + 1}. {question.text}<select aria-label={`ISI question ${index + 1}: ${question.text}`} required value={isi[index]} onChange={e => setIsi(isi.map((v,i) => i === index ? e.target.value : v))}><option value="">Choose your answer</option>{question.options.map((option,value) => <option value={value} key={value}>{value} - {option}</option>)}</select></label>)}
      </fieldset>
      <div className="assessment-progress"><p role="status">{answered} of 15 answered</p><progress aria-label="Assessment completion" value={answered} max={15}/></div>
      <button className="primary-btn" disabled={busy || answered !== 15}>{busy ? 'Saving assessments...' : optional ? 'Save questionnaire answers' : 'Save assessments and continue'}</button>
      <small>Based on the ESS and ISI forms in {schema.source}. The ISI period is the last two weeks; ESS concerns your usual recent life.</small>
    </form>}
  </section></main>;
}
