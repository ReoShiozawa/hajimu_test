// A calibration probe, NOT a browser layout benchmark. We compute the SHA from
// the actual outputs of every operation, outside the measured kernel interval.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {performance} from 'node:perf_hooks';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
const {seed} = JSON.parse(readFileSync(0,'utf8'));
const {countShown} = await import(pathToFileURL(resolve(process.argv[2])));
let state=seed>>>0;
const data=Int32Array.from({length:768},()=>{
  state=(Math.imul(1664525,state)+1013904223)>>>0;
  return (state>>>16)%256-128;
});
const limits=Array.from({length:64},(_,i)=>i*3-78);
for(let warm=0;warm<24;warm++) for (const threshold of limits) countShown(data,threshold);
const h=createHash('sha256'), ns=[];
for(let k=0;k<5;k++){
  const results=new Int32Array(64);
  const start=performance.now();
  for(let i=0;i<limits.length;i++) results[i]=countShown(data,limits[i]);
  ns.push((performance.now()-start)*1e6);
  h.update(JSON.stringify(Array.from(results)));
}
console.log(JSON.stringify({check:h.digest('hex'),metrics:{'countShown.batchNs':ns}}));
