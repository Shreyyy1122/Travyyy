import {useState} from 'react';
import {ArrowUpRight,CalendarDays,CheckCircle2,ChevronDown,MapPin,Route,Users,Wallet,AlertTriangle} from 'lucide-react';
import type {BudgetSummary} from './TravelTools';
export type Draft={destination_id:string;days?:number;budget?:number;travellers?:number;pace?:string;interests?:string[];transport?:string;stay?:string;budget_style?:string;start_date?:string|null;origin?:string};
export type ChatStop={id:string;name:string;area:string;description?:string;source_url?:string;group_estimate?:number;visit_minutes_estimate?:number};
export type ChatDay={day:number;title:string;date?:string|null;stops:ChatStop[];route_km_estimate?:number};
export type Alternative={label:string;estimated_total:number;over_budget:boolean;prompt:string};
export type PlanSettings=Omit<Draft,'destination_id'|'days'|'budget'|'travellers'>;
type Props={name:string;draft:Draft;summary:BudgetSummary;itinerary:ChatDay[];warnings?:string[];alternatives?:Alternative[];onAsk:(value:string)=>void;disabled?:boolean};
const money=(n:number)=>'₹'+n.toLocaleString('en-IN');
export function ChatPlan({name,draft,summary,itinerary,warnings,alternatives,onAsk,disabled}:Props){
 const [expanded,setExpanded]=useState<number[]>([1]);
 const target=draft.budget||summary.estimated_total;
 const ratio=target>0?Math.min(100,summary.estimated_total/target*100):100;
 const safePhoto=/^[a-z]+$/.test(draft.destination_id)?draft.destination_id:'goa';
 const toggle=(day:number)=>setExpanded(prev=>prev.includes(day)?prev.filter(x=>x!==day):[...prev,day]);
 return <div className="chat-itinerary">
   <div className="chat-trip-cover" style={{backgroundImage:'linear-gradient(110deg,rgba(10,36,29,.93),rgba(10,36,29,.28)), url(/photos/'+safePhoto+'.jpg)'}}>
    <div><span className="chat-trip-eyebrow"><MapPin size={13}/> {name}, India</span><h3>Your {draft.days}-day escape</h3><div className="chat-trip-meta"><span><Users size={15}/> {draft.travellers} traveller{draft.travellers===1?'':'s'}</span><span><CalendarDays size={15}/> {draft.days} days</span></div></div>
   </div>
   <div className="chat-cost">
    <div className="chat-cost-heading"><div><span>Estimated local total</span><strong>{money(summary.estimated_total)}</strong></div><span className={'chat-cost-status '+(summary.over_budget?'over':'under')}>{summary.over_budget?<AlertTriangle size={14}/>:<CheckCircle2 size={14}/>} {summary.over_budget?'Over budget':'Within estimate'}</span></div>
    <div className="chat-cost-progress" role="progressbar" aria-label="Estimated cost compared to budget target" aria-valuenow={ratio} aria-valuemin={0} aria-valuemax={100}><div style={{width:ratio+'%',background:summary.over_budget?'#b5654b':'#438360'}}/></div>
    <div className="chat-cost-caption"><span>Target {money(target)}</span><span>{money(Math.abs(summary.remaining))} {summary.over_budget?'over':'remaining'}</span></div>
    <div className="chat-cost-grid">{Object.entries(summary.breakdown).map(([k,v])=><div key={k}><span>{k}</span><b>{money(v)}</b></div>)}</div>
    <p className="chat-estimate-note">{summary.assumptions}. Estimated group costs; travel to/from the destination, taxes and live prices excluded.</p>
   </div>
   <div className="chat-days"><h4><Route size={17}/> Day-by-day itinerary</h4>
    {itinerary.map(day=><div key={day.day} className="chat-day"><button className="chat-day-toggle" aria-expanded={expanded.includes(day.day)} onClick={()=>toggle(day.day)}><span className="chat-day-number">{day.day}</span><span><b>{day.title}</b><small>{day.date?day.date+' · ':''}{day.stops.length} stops{day.stops.length>1&&typeof day.route_km_estimate==='number'?' · '+day.route_km_estimate+' km straight-line':''}</small></span><ChevronDown size={17} className={expanded.includes(day.day)?'turned':''}/></button>
     {expanded.includes(day.day)&&<div className="chat-day-stops">{day.stops.length===0?<p>Keep this day free for rest or optional activities.</p>:day.stops.map(stop=><div className="chat-stop" key={stop.id}><div><b>{stop.name}</b><span>{stop.area}{stop.visit_minutes_estimate?' · '+stop.visit_minutes_estimate+' min suggested':''}</span>{stop.source_url?.startsWith('https://')&&<a href={stop.source_url} target="_blank" rel="noopener noreferrer">Tourism source <ArrowUpRight size={12}/></a>}</div>{typeof stop.group_estimate==='number'&&<small>{money(stop.group_estimate)} reserve</small>}</div>)}</div>}
    </div>)}
   </div>
   {!!alternatives?.length&&<div className="chat-cost-alternatives"><h4><Wallet size={16}/> Lower-cost options</h4>{alternatives.map(a=><button key={a.prompt} disabled={disabled} onClick={()=>onAsk(a.prompt)}><span><b>{a.label}</b><small>{a.over_budget?'Still over target':'Within estimate'}</small></span><strong>{money(a.estimated_total)}</strong><ArrowUpRight size={15}/></button>)}</div>}
   <details className="chat-plan-notes"><summary>Planning assumptions & limitations</summary>{warnings?.length?<ul>{warnings.map(w=><li key={w}>{w}</li>)}</ul>:<p>Check current entry fees, hours, travel routes and availability. Distances are straight-line estimates, not driving routes.</p>}</details>
 </div>
}
