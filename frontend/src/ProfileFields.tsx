import { useState } from 'react';
export type Profile = Record<string, string | number | null>;
export const fields: [string,string,string][] = [
 ['birthdate','Birthdate','date'],['age','Age (if birthdate is not provided)','number'],
 ['gender','Gender','text'],['height_cm','Height (cm)','number'],['weight_kg','Weight (kg)','number'],
 ['work_schedule','Work schedule','text'],['smoking_status','Smoking status','text'],
 ['caffeine_use','Caffeine use','text'],['alcohol_use','Alcohol use','text'],
 ['physical_activity_level','Physical activity level','text'],['chronotype_score','Chronotype score (if assessed)','number']];
const frequency = ['Always','Often','Sometimes','Occasionally','Never'];
const choices: Record<string,string[]> = {
 gender:['Male','Female','Non-binary','Prefer not to say'],
 smoking_status:frequency,caffeine_use:frequency,alcohol_use:frequency,
 physical_activity_level:['Not active','Somewhat','Very active']};
const days=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];
type Shift = {day:string;start:string;end:string};
function readShifts(value: unknown): Shift[] {
 try { const parsed=JSON.parse(String(value)); return Array.isArray(parsed)?parsed.filter(s=>days.includes(s.day)&&typeof s.start==='string'&&typeof s.end==='string'):[]; } catch { return []; }
}
export default function ProfileFields({profile,locked=false}:{profile:Profile;locked?:boolean}) {
 const [height,setHeight]=useState(String(profile.height_cm??''));
 const [heightUnit,setHeightUnit]=useState('cm');
 const [feet,setFeet]=useState(''),[inches,setInches]=useState('');
 function convertHeight(ft:string,inch:string){setFeet(ft);setInches(inch);setHeight(ft===''&&inch===''?'':String(Math.round((Number(ft)*30.48+Number(inch)*2.54)*100)/100));}
 const [weight,setWeight]=useState(String(profile.weight_kg??''));
 const [shifts,setShifts]=useState<Shift[]>(()=>readShifts(profile.work_schedule));
 const legacy=profile.work_schedule && !String(profile.work_schedule).startsWith('[') ? String(profile.work_schedule):'';
 const bmi=Number(height)>0&&Number(weight)>0?(Number(weight)/(Number(height)/100)**2).toFixed(2):null;
 function update(day:string,key:'start'|'end',value:string){setShifts(shifts.map(s=>s.day===day?{...s,[key]:value}:s));}
 return <div className="profile-fields"><div className="form-grid">
 <div><label>Height unit<select disabled={locked} value={heightUnit} onChange={e=>{setHeightUnit(e.target.value);if(e.target.value==='ft'){const total=Number(height)/2.54;setFeet(height?String(Math.floor(total/12)):'');setInches(height?String(Math.round((total%12)*100)/100):'');}}}><option value="cm">Centimeters</option><option value="ft">Feet and inches</option></select></label>
 {heightUnit==='ft'&&<div className="form-grid"><label>Feet<input disabled={locked} type="number" min="0" max="9" step="any" value={feet} onChange={e=>convertHeight(e.target.value,inches)}/></label><label>Inches<input disabled={locked} type="number" min="0" max="11.99" step="any" value={inches} onChange={e=>convertHeight(feet,e.target.value)}/></label></div>}
 <label>Height (cm)<input disabled={locked} name="height_cm" type="number" min="0.1" max="300" step="any" readOnly={heightUnit==='ft'} value={height} onChange={e=>setHeight(e.target.value)}/></label>{heightUnit==='ft'&&<small>Converted automatically and saved in centimeters.</small>}</div>
 {fields.filter(([key])=>key!=='work_schedule'&&key!=='height_cm').map(([key,label,type])=><label key={key}>{label}
 {choices[key]?<select disabled={locked} aria-label={label} name={key} defaultValue={choices[key].find(v=>v.toLowerCase()===String(profile[key]??'').toLowerCase())??''}>
 <option value="">Select an option (unknown)</option>{choices[key].map(v=><option key={v} value={v}>{v}</option>)}</select>:
 <input disabled={locked} name={key} type={type} step={key==='height_cm'||key==='weight_kg'?'any':type==='number'?1:undefined}
 min={key==='height_cm'||key==='weight_kg'?0.1:type==='number'?0:undefined}
 max={key==='age'?120:key==='height_cm'?300:key==='weight_kg'?700:undefined}
 defaultValue={profile[key]??''} onChange={key==='height_cm'?e=>setHeight(e.target.value):key==='weight_kg'?e=>setWeight(e.target.value):undefined}/>}
 </label>)}</div>
 <div className="baseline-bmi">BMI: <strong>{bmi??'Add height and weight to calculate'}</strong></div>
 <fieldset className="work-schedule"><legend>Work schedule</legend>
 <p>Select the days you work, then enter each day's start and end time. Leave all days unselected if you do not work or your schedule is unknown.</p>
 {legacy&&<p className="previous-schedule">Previously saved schedule: {legacy}. Select your current days and times below.</p>}
 <input type="hidden" name="work_schedule" value={JSON.stringify(days.flatMap(day=>shifts.filter(s=>s.day===day)))}/>
 <div className="work-days">{days.map(day=>{const shift=shifts.find(s=>s.day===day);return <div className={'work-day'+(shift?' selected':'')} key={day}>
 <label className="day-toggle"><input type="checkbox" checked={!!shift} onChange={e=>setShifts(e.target.checked?[...shifts,{day,start:'',end:''}]:shifts.filter(s=>s.day!==day))}/>{day}</label>
 {shift&&<div className="shift-times"><label>Start time<input type="time" aria-label={day+' start time'} required value={shift.start} onChange={e=>update(day,'start',e.target.value)}/></label>
 <label>End time<input type="time" aria-label={day+' end time'} required value={shift.end} onChange={e=>update(day,'end',e.target.value)}/></label>
 {shift.start&&shift.end&&shift.end<=shift.start&&<small>Ends the following day.</small>}</div>}
 </div>})}</div></fieldset></div>;
}
