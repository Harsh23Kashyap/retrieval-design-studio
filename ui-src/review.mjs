import {review,packet} from './review-model.mjs';
const state={window:'test-01-streaming',scale:1,floor:0,all:false};
let data,controller;
const $=id=>document.getElementById(id);
const time=n=>n<1e6?(n/1000).toFixed(2)+' µs':(n/1e6).toFixed(2)+' ms';
function render(){
  const rows=review(data,state.window,state.scale,state.floor,state.all);
  $('window').value=state.window;$('budget').value=String(state.scale);$('floor').value=String(state.floor*100);$('all-repeats').checked=state.all;
  const window=data.windows.find(w=>w.window_id===state.window);
  $('context').textContent=`${window.pattern} · cohort ${window.cohort} · 128 requests · ${new Set(window.query_ids).size} distinct query IDs · every cache starts empty`;
  $('comparison').replaceChildren();
  for(const row of rows){
    const tr=document.createElement('tr');
    const cells=[row.label,row.point?row.point.design_id:'No selection',row.point?time(row.point.predicted_p95_ns*(row.policy==='conservative'?data.upper_factor:1)):'—',row.point?time(row.point.actual_p95_ns):'—',row.point?(row.point.actual_recall*100).toFixed(1)+'%':'—',row.point?row.over+'/3':'—',row.reason];
    cells.forEach((value,i)=>{const cell=document.createElement(i===0?'th':'td');if(i===0)cell.scope='row';cell.textContent=value;tr.append(cell);});
    tr.dataset.pass=String(row.passes);$('comparison').append(tr);
  }
  $('verdict').textContent=`${rows.filter(r=>r.passes).length} of 4 policies meet your saved-evidence checks at ${time(rows[0].budget)}.`;
  const fixed=rows[0];$('fixed-note').textContent=fixed.point?`Fixed cached BM25: median ${time(fixed.point.actual_p95_ns)}; three repeats ${fixed.repeats.map(time).join(', ')}. ${fixed.reason}.`:'Fixed control unavailable.';
  $('export').disabled=false;$('error').hidden=true;
}
function mount(){
  controller?.abort();controller=new AbortController();const options={signal:controller.signal};
  if(!data)return;
  $('window').replaceChildren(...data.windows.map(w=>{const o=document.createElement('option');o.value=w.window_id;o.textContent=`${w.pattern} · cohort ${w.cohort}`;return o;}));
  $('controls').addEventListener('change',()=>{try{state.window=$('window').value;state.scale=Number($('budget').value);state.floor=Number($('floor').value)/100;state.all=$('all-repeats').checked;render();}catch(e){$('error').textContent=e.message;$('error').hidden=false;$('export').disabled=true;}},options);
  $('reset').addEventListener('click',()=>{Object.assign(state,{window:'test-01-streaming',scale:1,floor:0,all:false});render();},options);
  $('export').addEventListener('click',()=>{try{const value=packet(data,state);const blob=new Blob([JSON.stringify(value,null,2)+'\n'],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='retrieval-review-'+state.window+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);$('status').textContent='Evidence packet downloaded.';}catch(e){$('status').textContent=e.message;}},options);
  document.querySelectorAll('#controls input,#controls select').forEach(el=>el.disabled=false);$('reset').disabled=false;
  render();$('loading').hidden=true;
}
async function load(){
  controller?.abort();data=null;$('export').disabled=true;$('reset').disabled=true;document.querySelectorAll('#controls input,#controls select').forEach(el=>el.disabled=true);
  $('retry').disabled=true;$('loading').hidden=false;
  try{
    const response=await fetch('review-data.json',{signal:AbortSignal.timeout(15000)});if(!response.ok)throw Error('Saved evidence could not be loaded.');
    const bytes=await response.arrayBuffer();if(bytes.byteLength>2e6)throw Error('Evidence exceeds the size limit.');
    const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(n=>n.toString(16).padStart(2,'0')).join('');
    if(hash!==document.querySelector('meta[name="evidence-sha256"]').content)throw Error('Evidence checksum mismatch.');
    data=JSON.parse(new TextDecoder().decode(bytes));if(data.windows.length!==24||data.points.length!==576||data.decisions.length!==288||data.repeats.length!==1728)throw Error('Incomplete evidence bundle.');
    mount();
  }catch(e){$('error').hidden=false;$('error').textContent=e.message;$('loading').hidden=true;$('export').disabled=true;}finally{$('retry').disabled=false;}
}
document.addEventListener('ui-content-restored',mount);
document.addEventListener('click',e=>{if(e.target.closest('#open-review'))$('review').open=true;if(e.target.closest('#retry'))load();if(e.target.closest('#theme')){const dark=document.documentElement.dataset.theme!=='dark';document.documentElement.dataset.theme=dark?'dark':'light';$('theme').textContent=dark?'Light theme':'Dark theme';}});
load();
