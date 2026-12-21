import React,{useEffect,useState} from 'react';
import { CloudSun, MapPin, BedDouble, Train, ArrowUpRight, RefreshCw, LoaderCircle, Wallet, AlertTriangle, CalendarDays, CheckCircle2, Route } from 'lucide-react';
const API=import.meta.env.VITE_API_URL||'http://localhost:8000';
type Forecast={date:string;high:number|null;low:number|null;rain_probability:number|null;condition:string};
type Listing={name:string;type:string;distance_km:number;map_url:string};
type Data={status?:string;source:string;notice?:string;fetched_at?:string;days?:Forecast[];items?:Listing[];embed_url?:string;url?:string};
export type BudgetSummary={breakdown:Record<string,number>;estimated_total:number;remaining:number;over_budget:boolean;scope:string;assumptions:string};
const money=(value:number)=>'₹'+value.toLocaleString('en-IN');
export function BudgetPanel({summary,warnings,target}:{summary:BudgetSummary;warnings?:string[];target:number}){
 return <section className="panel budget-panel"><div className="panel-title"><div><h2>Budget breakdown</h2><p>{summary.scope}</p></div><Wallet size={25} className="green"/></div>
  <div className="budget-kpis"><div><small>Budget target</small><b>{money(target)}</b></div><div><small>Estimated total</small><b>{money(summary.estimated_total)}</b></div><div className={summary.over_budget?'over':'under'}><small>{summary.over_budget?'Estimated overrun':'Remaining for other costs'}</small><b>{money(Math.abs(summary.remaining))}</b></div></div>
  <div className="cost-bar" aria-label="Estimated cost relative to target"><div style={{width:Math.min(100,summary.estimated_total/target*100)+'%',background:summary.over_budget?'#b5654b':'#438360'}}/></div>
  <div className="cost-grid">{Object.entries(summary.breakdown).map(([label,val])=><div key={label}><span>{label}</span><b>{money(val)}</b></div>)}</div>
  <p className="small-note">{summary.assumptions}</p>{warnings?.map((w,index)=><div key={index} className="notice"><AlertTriangle size={17}/>{w}</div>)}</section>
}
function External({href,children}:{href:string;children:React.ReactNode}){return <a className="external-link" href={href} target="_blank" rel="noopener noreferrer">{children}<ArrowUpRight size={14}/></a>}
export function placeMap(name:string,destination:string){return 'https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(name+', '+destination+', India')}
export function TravelTools({id,name,startDate,days=3,origin='',transport='flexible'}:{id:string;name:string;startDate?:string|null;days?:number;origin?:string;transport?:string}){
 const [tab,setTab]=useState<'weather'|'map'|'hotels'|'transport'>('weather'),[active,setActive]=useState(false),[attempt,setAttempt]=useState(0),[data,setData]=useState<Data|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 useEffect(()=>{setData(null);setError('');if(!active){setBusy(false);return}let cancelled=false;const controller=new AbortController();setBusy(true);
  const path=tab==='weather'||tab==='map'?tab:'nearby?category='+tab;
  fetch(API+'/api/live/'+encodeURIComponent(id)+'/'+path,{signal:controller.signal}).then(async r=>{if(!r.ok)throw Error('Data service unavailable');return await r.json() as Data}).then(d=>{if(!cancelled)setData(d)}).catch(()=>{if(!cancelled)setError('Unable to connect to live data. Try again or use the external links.')}).finally(()=>{if(!cancelled)setBusy(false)});
  return()=>{cancelled=true;controller.abort()};
 },[id,tab,active,attempt]);
 const forecasts=data?.days||[];
 const relevant=startDate?forecasts.filter(d=>d.date>=startDate&&d.date<new Date(Date.parse(startDate+'T00:00:00Z')+days*86400000).toISOString().slice(0,10)):forecasts.slice(0,5);
 const directions='https://www.google.com/maps/dir/?api=1&destination='+encodeURIComponent(name+', India')+(origin?'&origin='+encodeURIComponent(origin+', India'):'')+(transport==='road'?'&travelmode=driving':transport==='train'?'&travelmode=transit':'');
 const select=(t:typeof tab)=>{setTab(t);setActive(true)};
 return <section className="panel live-panel"><div className="panel-title"><div><h2>Travel essentials</h2><p>Real-world information for {name}</p></div><span className="quick-icon mint"><Route size={22}/></span></div>
  <div className="live-tabs">{([{key:'weather',title:'Weather',icon:CloudSun},{key:'map',title:'Map',icon:MapPin},{key:'hotels',title:'Stays',icon:BedDouble},{key:'transport',title:'Transport',icon:Train}] as const).map(t=><button type="button" className={'chip '+(tab===t.key?'active':'')} key={t.key} onClick={()=>select(t.key)}><t.icon size={15}/>{t.title}</button>)}</div>
  {!active?<div className="live-placeholder"><CloudSun size={27}/><p>Check the forecast or explore real mapped hotels and transport hubs.</p><button className="outline" onClick={()=>setActive(true)}>Load live forecast <ArrowUpRight size={15}/></button></div>:busy?<div className="live-placeholder"><LoaderCircle className="spin" size={23}/> Fetching {tab}…</div>:error?<div className="notice"><AlertTriangle size={18}/>{error}</div>:data&&<>
   <div className="live-source"><span><span className={'status-dot '+(data.status==='unavailable'?'offline':'online')}/>{data.status==='unavailable'?'Source unavailable':data.status==='live'?'Live source':'Map source'} · {data.source}</span><button type="button" className="text-button" onClick={()=>setAttempt(a=>a+1)}><RefreshCw size={14}/> Refresh</button></div>
   {data.notice&&<p className="small-note">{data.notice}</p>}
   {tab==='weather'&&data.status==='live'&&<>{startDate&&relevant.length===0?<p className="notice">Your dates are outside the available forecast window. Check closer to departure.</p>:<><div className="weather-grid">{relevant.map(f=><div key={f.date}><small>{new Date(f.date+'T00:00:00Z').toLocaleDateString('en-IN',{weekday:'short',day:'numeric',month:'short',timeZone:'UTC'})}</small><CloudSun size={21}/><b>{f.high==null?'—':Math.round(f.high)+'°'}/{f.low==null?'—':Math.round(f.low)+'°'}</b><span>{f.condition}</span><small>{f.rain_probability==null?'Rain data unavailable':f.rain_probability+'% precipitation'}</small></div>)}</div>{startDate&&relevant.length<days&&<p className="small-note">Only dates inside the current forecast window are shown.</p>}</>}</>}
   {tab==='map'&&data.embed_url&&<><iframe className="live-map" title={'OpenStreetMap of '+name} loading="lazy" src={data.embed_url}/>{data.url&&<External href={data.url}>Open larger map</External>}</>}
   {(tab==='hotels'||tab==='transport')&&data.status==='live'&&<div className="live-list">{data.items?.length?data.items.map((l,i)=><article key={l.map_url+'-'+i}><span className="live-list-icon">{tab==='hotels'?<BedDouble size={17}/>:<Train size={17}/>}</span><div><b>{l.name}</b><small>{l.type.replace(/_/g,' ')} · {l.distance_km} km from centre</small></div><External href={l.map_url}>Map</External></article>):<p className="small-note">No named matching places returned. Try the map search.</p>}</div>}
   {data.fetched_at&&<p className="small-note">Retrieved {new Date(data.fetched_at).toLocaleString('en-IN')}. Source data may change.</p>}
  </>}
  <div className="live-links">{tab==='weather'&&<External href="https://open-meteo.com/">Forecast source</External>}{tab==='map'&&<External href={directions}>Get directions</External>}{tab==='hotels'&&<><External href={placeMap('Hotels',name)}>Search hotels on Maps</External><External href={'https://www.booking.com/searchresults.html?ss='+encodeURIComponent(name+', India')}>Check availability</External></>}{tab==='transport'&&<><External href={directions}>Route from origin</External><External href="https://www.irctc.co.in/">Train schedules</External><External href="https://www.google.com/travel/flights">Flight search</External><External href="https://www.redbus.in/">Bus search</External></>}</div>
  {tab==='hotels'||tab==='transport'?<p className="small-note">Listings and links are discovery tools, not live prices, availability or confirmed schedules.</p>:null}
 </section>
}
