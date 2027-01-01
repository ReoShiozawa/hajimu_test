// Corpus rows belong to the caller. Send back state *after* invoking the function.
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';
const kernels = await import(pathToFileURL(resolve(process.argv[2])));
for (const line of readFileSync(0, 'utf8').trim().split('\n')) {
  const {id, fn, args} = JSON.parse(line);
  const f = kernels[fn];
  if (typeof f !== 'function') throw Error('missing exported kernel: ' + fn);
  let outcome;
  try { outcome = {ok:f(...args)}; }
  catch (err) {
    if (!(err instanceof TypeError || err instanceof RangeError)) throw err;
    outcome = {refuse:'bounded-kernel'};
  }
  console.log(JSON.stringify({id,outcome,after:args}));
}
