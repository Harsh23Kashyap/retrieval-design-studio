import fs from 'node:fs';import assert from 'node:assert/strict';import {review,packet} from './review-model.mjs';
const data=JSON.parse(fs.readFileSync(new URL('../site-v2/review-data.json',import.meta.url)));
let cases=0;
for(const w of data.windows)for(const scale of [.5,1,2])for(const floor of [0,.75,1])for(const all of [false,true]){
 const rows=review(data,w.window_id,scale,floor,all);assert.equal(rows.length,4);
 for(const r of rows){const source=data.decisions.find(x=>x.window_id===w.window_id&&x.budget_scale===scale&&x.policy===r.policy);assert.deepEqual(r.decision,source);if(r.point){assert.equal(r.over,r.repeats.filter(n=>n>data.reference_budget_ns*scale).length);assert.equal(r.passes,r.point.actual_p95_ns<=r.budget&&r.point.actual_recall>=floor&&(!all||!r.over));}else assert.equal(r.passes,false);}
 cases++;
}
assert.throws(()=>review(data,'wrong',1));assert.throws(()=>review(data,data.windows[0].window_id,1,NaN));
assert.throws(()=>review(data,data.windows[0].window_id,4));
const missing=structuredClone(data);missing.repeats=[];assert.throws(()=>review(missing,missing.windows[0].window_id,1));
const counts={};for(const w of data.windows)for(const r of review(data,w.window_id,1))counts[r.policy]=(counts[r.policy]||0)+Number(r.decision.accepted);
assert.deepEqual(counts,{'fit-fixed':24,point:22,conservative:6,'fixed-bm25':24});
assert.equal(packet(data,{window:data.windows[0].window_id,scale:1,floor:0,all:false}).reader_thresholds_are_post_hoc,true);
console.log(JSON.stringify({pass:true,cases,invalidChecks:4,primaryAccepted:counts}));
