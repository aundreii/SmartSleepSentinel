import {useEffect,useState,type FormEvent} from 'react';
type Api=<T>(path:string,method?:string,body?:unknown)=>Promise<T>;
type Question={key:string;label:string;options:{value:number;label:string}[]};
type State={questions:Question[];answers:Record<string,number|null>;missing:string[];ready:boolean;questions_complete:boolean;locked:boolean;chronotype_score:number|null;message:string};
const raceChoiceLabels:Record<number,string>={1:'Western/American',2:'Asian',3:'African',4:'Hispanic'};
export default function ModelInputs({api,onComplete}:{api:Api;onComplete?:()=>Promise<void>}){
 const [data,setData]=useState<State|null>(null),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{let active=true;api<State>('/model-inputs').then(d=>{if(active)setData(d)}).catch(e=>{if(active)setError(e.message)});return()=>{active=false}},[]);
 async function save(e:FormEvent<HTMLFormElement>){
  e.preventDefault();if(!data)return;setBusy(true);setError('');setNotice('');
  const form=new FormData(e.currentTarget);
  const answers=Object.fromEntries(data.questions.map(q=>[q.key,form.get(q.key)===''?null:Number(form.get(q.key))]));
  try{await api('/model-inputs','PUT',{answers});const updated=await api<State>('/model-inputs');setData(updated);if(onComplete&&updated.questions_complete){await onComplete();}setNotice('Prediction answers saved to your Excel workbook.');}
  catch(e){setError((e as Error).message)}finally{setBusy(false)}
 }
 return <section className="card questionnaire-card"><h2>Morningness-Eveningness Questionnaire</h2>

 {error&&<div className="error" role="alert">{error}</div>}{notice&&<p role="status">{notice}</p>}
 {!data?<p>Loading prediction questions...</p>:<>
 <div className="model-note"><div><strong>{onComplete?(data.questions_complete?'Prediction questions complete':'Complete your prediction questions'):data.ready?'Additional prediction inputs complete':'Prediction inputs need attention'}</strong>{onComplete&&<p>Answer every question to finish account setup. Your answers are saved with your profile.</p>}
 <p>Calculated modified MEQ score: {data.chronotype_score??'Complete all five chronotype answers'}</p></div></div>
 <form className="form" onSubmit={save}><fieldset disabled={data.locked} style={{border:0,padding:0,margin:0,minWidth:0}}><div className="profile-fields"><div className="form-grid">
 {data.questions.map(q=><label key={q.key}>{q.label}{q.options.length?<select required={!!onComplete} aria-label={q.label} name={q.key} defaultValue={data.answers[q.key]??''}>
 <option value="">Unknown / not answered</option>{q.options.map(o=><option key={o.value} value={o.value}>{q.key==='race1c'?(raceChoiceLabels[o.value]??o.label):o.label}</option>)}
 {q.key==='race1c'&&<option value="-1">Not represented / prefer not to say</option>}
 </select>:<input aria-label={q.label} name={q.key} required={!!onComplete} type="number" min={0} max={q.key==='extrahrs5'?31:100} step={1} defaultValue={data.answers[q.key]??''}/>}</label>)}
 </div></div><label className="baseline-confirm"><input type="checkbox" checked={data.locked?true:undefined} required/> I reviewed these answers, including the past-four-week symptom questions.</label>
 {!data.locked&&<button className="primary-btn" disabled={busy}>{busy?'Saving...':onComplete?'Save answers and enter workspace':'Save prediction answers'}</button>}</fieldset></form></>}
 </section>
}
