export const policies = [['fit-fixed','Fixed cached BM25'],['point','Point selector'],['conservative','Upper selector'],['fixed-bm25','Uncached BM25']];
export function review(data, windowId, scale, floor=0, requireAll=false){
  if(!data.windows.some(w=>w.window_id===windowId)||![.5,1,2].includes(scale)||!Number.isFinite(floor)||floor<0||floor>1)throw Error('Choose a recorded window, study budget and recall target from 0 to 100%.');
  const budget=data.reference_budget_ns*scale;
  return policies.map(([policy,label])=>{
    const decision=data.decisions.find(r=>r.window_id===windowId&&r.budget_scale===scale&&r.policy===policy);
    if(!decision)throw Error('Saved policy decision missing.');
    const point=decision.design_id?data.points.find(r=>r.window_id===windowId&&r.design_id===decision.design_id):null;
    const repeats=point?data.repeats.filter(r=>r.window_id===windowId&&r.design_id===point.design_id).map(r=>r.p95_ns):[];
    if(point&&repeats.length!==3)throw Error('Three timing repetitions are required.');
    const over=repeats.filter(n=>n>budget).length;
    const passes=!!point&&point.actual_p95_ns<=budget&&point.actual_recall>=floor&&(!requireAll||over===0);
    return {policy,label,decision,point,repeats,over,budget,passes,reason:!point?'Declined by selector':point.actual_p95_ns>budget?'Median exceeds budget':point.actual_recall<floor?'Below reader recall target':requireAll&&over?'At least one repeat exceeds budget':'Meets these saved-evidence checks'};
  });
}
export function packet(data,state){return {scope:'Retrospective review of saved local SciFact measurements; no new benchmark or deployment guarantee',study:'Original frozen study; v2 application integration only',window_id:state.window,study_budget_scale:state.scale,reader_recall_target:state.floor,reader_requires_all_repeats:state.all,reader_thresholds_are_post_hoc:true,results:review(data,state.window,state.scale,state.floor,state.all),source_sha256:data.source_sha256,limitations:data.limitations};}
