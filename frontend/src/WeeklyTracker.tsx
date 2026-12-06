import {useEffect,useState} from 'react';
import {CheckCircle2, Circle, ChevronLeft, ChevronRight, CalendarDays} from 'lucide-react';
import './weekly-tracker.css';
import type {Log} from './App';
const iso=(d:Date)=>[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
export type Monitoring={active_logs?:Log[];period_start:string|null;week_start:string|null;week_end:string|null;valid_log_count:number;remaining_logs:number;ready:boolean;awaiting_restart:boolean;invalid_dates:string[]};
export default function WeeklyTracker({logs,onSelect,monitoring,onPredict}:{onPredict?:()=>Promise<void>;monitoring?:Monitoring|null;logs:{date:string}[];onSelect:(date:string)=>void}){
 const [predicting,setPredicting]=useState(false);
 const [offset,setOffset]=useState(0),[today,setToday]=useState(()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Manila',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()));
 useEffect(()=>{const timer=setInterval(()=>setToday(new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Manila',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())),30000);return()=>clearInterval(timer);},[]);
 const start=new Date(today+'T12:00:00');
 start.setDate(start.getDate()-start.getDay()+offset*7);
 const days=Array.from({length:7},(_,i)=>{const d=new Date(start);d.setDate(d.getDate()+i);return d;});
 const saved=new Set(logs.map(log=>log.date));
 const count=days.filter(d=>saved.has(iso(d))).length;
 return <section className="card weekly-tracker" aria-label="Weekly sleep log tracker">
 <div className="weekly-heading"><div><h2><CalendarDays size={20}/> Weekly log tracker</h2><p>Saved entries from your sleep journal. Only today can receive a new log or changes. Past logs are read-only.</p></div>
 <div className="weekly-navigation"><button type="button" className="outline-btn" aria-label="Previous week" disabled={offset===-1} onClick={()=>setOffset(-1)}><ChevronLeft size={18}/></button>
 <strong>{offset===0?'Current week':'Previous week'}</strong><button type="button" className="outline-btn" aria-label="Next week" disabled={offset===0} onClick={()=>setOffset(0)}><ChevronRight size={18}/></button></div></div>
 {monitoring&&<div className="model-note"><div><strong>Prediction diary: {monitoring.valid_log_count} valid logged days</strong><p>{monitoring.awaiting_restart?'Your previous period was invalidated. Your next log starts a new period.':monitoring.period_start?`Active period started ${monitoring.period_start}. ${monitoring.valid_log_count<14?monitoring.remaining_logs+" more logged days needed for the 14-log prediction.":monitoring.valid_log_count<30?(30-monitoring.valid_log_count)+" more logged days needed for the 30-log prediction.":"Both logging milestones reached."}`:'Save your first log to start your monitoring period.'}</p><p>Predictions use your first 14 valid logged days, then all 30 at the second milestone; dates do not need to be consecutive. Each seven-day week starts from your first log or restart. A completed week with four or fewer logs resets the active period.</p>{monitoring.week_start&&<p>Current monitoring week: {monitoring.week_start} to {monitoring.week_end}.</p>}{monitoring.ready&&<p>Prediction milestone reached. Results require complete model inputs and weekday and weekend entries.</p>}<button type="button" className="primary-btn" disabled={!monitoring.ready||predicting} onClick={async()=>{setPredicting(true);try{await onPredict?.();}finally{setPredicting(false);}}}>{predicting?"Checking prediction...":"Check milestone prediction"}</button></div></div>}
 <p className="weekly-range">{days[0].toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'})} - {days[6].toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'})}</p>
 <div className="weekly-days">{days.map(d=>{const date=iso(d),done=saved.has(date),future=date>today,status=done?(monitoring?.invalid_dates.includes(date)?'Saved - invalid period':'Log saved'):future?'Upcoming':'No log';
 return <button type="button" key={date} className={'weekly-day '+(done?'logged':future?'future':'missing')+(date===today?' tracker-today':'')} disabled={date!==today}
 aria-label={date+': '+status} aria-current={date===today?'date':undefined} onClick={()=>onSelect(date)}>
 <span>{d.toLocaleDateString('en-US',{weekday:'short'})}</span><strong>{d.getDate()}</strong>{done?<CheckCircle2 size={22}/>:<Circle size={22}/>}<span>{status}</span>{date===today&&<small>Today</small>}
 </button>})}</div>
 <p className="weekly-count" role="status">{count} of 7 days logged in this calendar week{offset===-1?' (previous week)':''}. Future days are marked Upcoming.</p>
 </section>;
}
