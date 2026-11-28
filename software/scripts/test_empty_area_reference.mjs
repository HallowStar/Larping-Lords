// Runs the exact app detector; no mock detector and no AI requests.
import { readFile, writeFile } from 'node:fs/promises';
import { ItemDetector, frameDifference } from '../detector.js';
const folder = new URL('../outputs/empty-area-reference/', import.meta.url);
const image = async name => new Uint8ClampedArray(await readFile(new URL(`${name}.rgba`, folder)));
const frames = Object.fromEntries(await Promise.all(['empty','can','can_left','can_right','brightness','shadow','camera_shift','tiny','low_contrast'].map(async name => [name,await image(name)])));
const repeat = (name,count) => Array(count).fill(name);
const cases = [
 ['Empty surface',repeat('empty',40),0,'No capture when the inspection area stays empty.'],
 ['Can added and kept still',repeat('can',35),1,'One capture, with no repeats while the same item stays.'],
 ['Moving can, then settled',[...Array.from({length:20},(_,i)=> i%2?'can_left':'can_right'),...repeat('can',15)],1,'No capture during movement; one after settling.'],
 ['Remove and add again',[...repeat('can',20),...repeat('empty',15),...repeat('can',20)],2,'Clearance rearms the next item.'],
 ['Uniform brightness change',repeat('brightness',35),0,'Exposure compensation should avoid a false capture.'],
 ['Tiny item',repeat('tiny',30),1,'Sensitivity challenge: item should ideally be noticed.'],
 ['Low-contrast item proxy',repeat('low_contrast',30),1,'Sensitivity challenge: subtle change should ideally be noticed.'],
 ['Localized shadow proxy',repeat('shadow',30),0,'False-positive challenge: a shadow is not a waste item.'],
 ['Camera moved 8px / 5px',repeat('camera_shift',30),0,'False-positive challenge: camera movement is not an item.'],
];
const rows=[];
for (const [name,sequence,expectedCaptures,expectation] of cases) {
 const detector = new ItemDetector(); detector.calibrate(); let now=-1800;
 for(let i=0;i<9;i++) detector.update(frames.empty,now+=200);
 const timeline=[]; const captures=[];
 for (let i=0;i<sequence.length;i++) {
  const result=detector.update(frames[sequence[i]],now+=200);
  timeline.push({seconds:i/5,fixture:sequence[i],...result});
  if(result.capture){captures.push(i/5);detector.finish();}
 }
 rows.push({name,expectation,expectedCaptures,captures,matched:captures.length===expectedCaptures,
   maxAreaChanged:Math.max(...timeline.map(row=>row.occupancy||0)),timeline});
}
const raw=await readFile(new URL('reference-crop.rgba',folder)); const stride=160*120*4;
const detector=new ItemDetector(); detector.calibrate(); let now=-1800;
for(let i=0;i<9;i++)detector.update(raw.subarray(0,stride),now+=200);
const natural=[];
for(let i=0;i<raw.length/stride;i++){
 const state=detector.update(raw.subarray(i*stride,(i+1)*stride),now+=200);
 natural.push({seconds:i/5,...state});if(state.capture)detector.finish();
}
const states={};for(const row of natural)states[row.status]=(states[row.status]||0)+1;
const metrics={};for(const [name,frame] of Object.entries(frames))metrics[name]=frameDifference(frame,frames.empty);
// Save an inspectable mask using the same colour compensation and threshold.
const frame=frames.can, reference=frames.empty;const shifts=[[],[],[]];
for(let i=0;i<frame.length;i+=64)for(let c=0;c<3;c++)shifts[c].push(frame[i+c]-reference[i+c]);
const offset=shifts.map(values=>values.sort((a,b)=>a-b)[Math.floor(values.length/2)]);const mask=Buffer.alloc(frame.length);
for(let i=0;i<frame.length;i+=4){const changed=Math.max(...offset.map((v,c)=>Math.abs(frame[i+c]-reference[i+c]-v)))>24;mask[i]=mask[i+1]=mask[i+2]=changed?255:0;mask[i+3]=255;}
await writeFile(new URL('mask.rgba',folder),mask);
const report={scope:'Development reference tests using the unchanged detector.js. Controlled composites and an unrelated outdoor reference video; not tray accuracy. No API requests.',
 settings:detector.options,cases:rows,metrics,naturalVideo:{frames:natural.length,states,captures:natural.filter(row=>row.capture).map(row=>row.seconds),timeline:natural,
 note:'First inspected empty pavement crop repeated 1.8s for calibration, then 40 seconds of real video. People are scene changes, not trash. No ground-truth annotations; no precision/recall claim.'}};
await writeFile(new URL('results.json',folder),JSON.stringify(report,null,2));
for(const row of rows)console.log(`${row.matched?'MATCH':'LIMITATION'} ${row.name}: ${row.captures.length} capture(s), expected ${row.expectedCaptures}, area change ${(row.maxAreaChanged*100).toFixed(1)}%, capture at ${row.captures.join(', ')}s`);
console.log('Reference video states:',states,'captures:',report.naturalVideo.captures);
