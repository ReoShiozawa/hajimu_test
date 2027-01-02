import { readFileSync } from 'node:fs';
const {instance} = await WebAssembly.instantiate(readFileSync(process.argv[2]), {});
const {memory,buffer,code,count,units,projection} = instance.exports;
for (const line of readFileSync(0,'utf8').trim().split('\n')) {
  const {id,fn,args} = JSON.parse(line);
  const views = args.map((a,i) => {
    if (!Array.isArray(a)) return null;
    if (a.length > 4097) throw Error('corpus exceeds test adapter storage');
    const v = new Int32Array(memory.buffer,buffer(i),a.length);
    v.set(a);
    return v;
  });
  let value;
  if (fn === 'countShown') value=count(args[0].length,args[1]);
  else if (fn === 'sumUnits') value=units(args[0].length,args[1].length);
  else if (fn === 'projectX') value=projection(args[0].x,args[0].y,args[1]);
  else throw Error('unknown kernel');
  const rc=code();
  if (rc !== 0 && (rc !== 1 || value !== 0)) throw Error('invalid WASM sentinel');
  console.log(JSON.stringify({id,outcome:rc?{refuse:'bounded-kernel'}:{ok:value},
      after:args.map((a,i)=>views[i] ? Array.from(views[i]) : a)}));
}
