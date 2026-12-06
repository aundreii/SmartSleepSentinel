import { useEffect, useState, type FormEvent } from 'react';
type Api = <T>(path: string, method?: string, body?: unknown) => Promise<T>;
import ProfileFields, {fields, type Profile} from './ProfileFields';
export default function Baseline({api,onComplete}: {api:Api;onComplete:()=>Promise<void>}) {
 const [profile,setProfile]=useState<Profile|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{let active=true;api<Profile>('/profile').then(p=>{if(active){setProfile(p);}}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[]);
 async function save(e:FormEvent<HTMLFormElement>){
  e.preventDefault();setBusy(true);setError('');
  const form=new FormData(e.currentTarget);
  const body=Object.fromEntries(fields.map(([key,,type])=>{const v=String(form.get(key)||'').trim();return [key,type==='number'?v===''?null:Number(v):type==='date'?v||null:v];}));
  try{await api('/profile','PUT',{...body,baseline_confirmed:true});await onComplete();}
  catch(e){setError((e as Error).message);}finally{setBusy(false);}
 }
 return <section><h2>Baseline profile</h2><p>Complete and confirm your profile before continuing. Enter your birthdate or age. Leave unknown values blank. Chronotype is optional if it has not been assessed.</p>
 {error&&<div className="error" role="alert">{error}</div>}
 {!profile?<p>Loading profile...</p>:<form className="form" onSubmit={save}><ProfileFields profile={profile}/>
 <label className="baseline-confirm"><input type="checkbox" required/> I have reviewed my baseline answers and left unknown measurements blank.</label>
 <button className="primary-btn" disabled={busy}>{busy?'Saving profile...':'Save baseline and continue'}</button></form>}
 </section>;
}
