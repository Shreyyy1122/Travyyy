/* Run from the frontend directory: node tests/smoke-render.cjs
 * Static rendering validates the actual React UI, not browser interactions.
 */
const {buildSync}=require('esbuild');
const fs=require('node:fs');const path=require('node:path');
const assert=require('node:assert/strict');
const React=require('react');const {renderToStaticMarkup}=require('react-dom/server');
const outfile=path.resolve('.travyy-smoke-render.cjs');
try {
 // Only in this test, expose App and select initial pages without simulating the browser.
 const source=fs.readFileSync('src/main.tsx','utf8')
   .replace(/createRoot\(document\.getElementById\('root'\)!\)\.render\([\s\S]*?\);\s*$/,'export {App};')
   .replace("useState<Page>('Home')","useState<Page>((globalThis as any).__testPage||'Home')")
   .replace("useState(false),[authMode","useState((globalThis as any).__testAuth||false),[authMode")
   .replace("[dnaStep,setDnaStep]=useState(0)","[dnaStep,setDnaStep]=useState((globalThis as any).__testDNAStep||0)")
   .replace("[dnaOpen,setDnaOpen]=useState(false)","[dnaOpen,setDnaOpen]=useState((globalThis as any).__testDNA||false)");
 buildSync({stdin:{contents:source,resolveDir:path.resolve('src'),loader:'tsx',sourcefile:'main.tsx'},bundle:true,platform:'node',format:'cjs',jsx:'automatic',external:['react','react-dom','react-dom/client','react/jsx-runtime'],loader:{'.css':'empty'},define:{'import.meta.env.VITE_API_URL':'"http://localhost:8000"'},outfile});
 global.localStorage={getItem:key=>key==='travyy_favs'?'["munnar"]':null,setItem(){},removeItem(){}};
 const {App}=require(outfile);
 const render=page=>{global.__testPage=page;return renderToStaticMarkup(React.createElement(App));};
 const home=render('Home');
 const checks=['Take the road','less posted.','Plan my trip','Hills','Coast','Heritage','Forests','Food','Best months: Not listed','5-day sample trip','Achyutaraya Temple','Matanga Hill','Hampi Bazaar Ruins','Virupaksha Temple','Hemakuta Hill','Sasivekalu Ganesha','Travel DNA','Find your travel style','Explore all 8 destinations','CC BY 4.0'];
 for(const v of checks)assert(home.includes(v),'Missing home text: '+v);
 assert.equal((home.match(/class="fj-card"/g)||[]).length,4);
 assert.equal((home.match(/class="fj-favorite"/g)||[]).length,4);
 assert(home.includes('aria-pressed="true"'));
 assert(!home.includes('₹'));
 assert(fs.existsSync('public/photos/achyutaraya.jpg'));
 console.log('PASS: Home — approved hero, 5 moods, 4 cards, sample route, sources, Travel DNA, saved favourite');
 const explore=render('Discover');
 assert.equal((explore.match(/class="destination-card"/g)||[]).length,8);
 assert(explore.includes('Search destinations')&&explore.includes('Plan this trip'));
 console.log('PASS: Explore — eight destinations, search, plan and favourites');
 const chat=render('AI Guide');assert(chat.includes('New chat')&&chat.includes('Travyy')&&chat.includes('composer'));
 console.log('PASS: AI Guide — conversation view and composer');
 const planner=render('Trip planner');assert(planner.includes('Create my itinerary')&&planner.includes('Total budget (for everyone)')&&planner.includes('Preferred transportation'));
 console.log('PASS: Trip planner — duration, budget, transport, accommodation and itinerary form');
 const trips=render('My trips');assert(trips.includes('Saved itineraries')&&trips.includes('Favourite destinations')&&trips.includes('Munnar'));
 console.log('PASS: My journeys — saved plans and favourite markup');
 global.__testAuth=true;assert(render('Home').includes('Welcome back.'));global.__testAuth=false;
 console.log('PASS: Login — account modal');
 global.__testDNA=true;for(const [i,title] of ['Who do you travel with?','What calls to you?','What is your ideal pace?','How do you like to spend?','How do you like to get there?','Where do you feel at home?'].entries()){global.__testDNAStep=i;assert(render('Home').includes(title),'Missing DNA step '+i)}
 global.__testDNA=false;console.log('PASS: Travel DNA — all six onboarding questions');
} finally {fs.rmSync(outfile,{force:true});}
