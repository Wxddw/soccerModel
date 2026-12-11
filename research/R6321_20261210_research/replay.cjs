
const assert=require('node:assert/strict'), fs=require('node:fs');
const {top,devig}=require('./model.cjs');
const W=['胜','平','负'], J=['让胜','让平','让负'];
const s=a=>a.reduce((x,y)=>x+y,0), cl=d=>d>0?0:d<0?2:1;
function aggregates(q,idx,n){const a=Array(n).fill(0);q.forEach((v,i)=>a[idx[i]]+=v);return a;}
const ll=(p,i)=>-Math.log(p[i]), br=(p,i)=>s(p.map((v,k)=>(v-(i===k?1:0))**2));
function audit(x){
 const n=x.q.length,d=x.q.flat().map((_,i)=>Math.floor(i/n)-i%n), q=x.q.flat(),
   wi=d.map(cl), ji=d.map(v=>cl(v+x.line)), gi=d.map((_,i)=>Math.min(Math.floor(i/n)+i%n,7));
 const w=aggregates(q,wi,3), g=aggregates(q,gi,8), j=aggregates(q,ji,3), wt=top(w,2);
 assert.ok(Math.abs(s(q)-1)<1e-7);
 const tc=top(q,1)[0],exact1=tc===n+1,olc=wt.every(k=>k!==1)&&Math.abs(w[0]-w[2])<=.05&&exact1;
 const tailActive=x.raw.goals[0]==='6'||x.raw.goals[0]==='7+';
 const gate=wt[0]!==1&&w[wt[0]]>=.50;
 const emc=gate&&cl(-x.line)===wt[0];
 let v=q.map((p,i)=>p*(emc&&d[i]===-x.line?1.2:1));
 for(let i=0;i<400;i++)for(const [t,idx] of [[w,wi],[g,gi]]){const a=aggregates(v,idx,t.length);v=v.map((p,k)=>p*t[idx[k]]/a[idx[k]]);}
 const j2=aggregates(v,ji,3);assert.ok([w,g].every((a,k)=>a.every((u,i)=>Math.abs(u-aggregates(v,k?gi:wi,a.length)[i])<1e-8)));
 const rejectEV=x.w.length===3?devig(x.w).every((p,i)=>p*x.w[i]-1<0):null;
 return {id:x.id,w,j,j2,olc,tailActive,gate,emc,rejectEV,olc_w:olc?[x.raw.wdl[0],'平']:x.raw.wdl,
   baseline_hand:top(j,2).map(i=>J[i]), emc_hand:top(j2,2).map(i=>J[i]),raw:x.raw,line:x.line,goal_p:g};
}
const frozen=JSON.parse(fs.readFileSync(process.argv[2])), settled=JSON.parse(fs.readFileSync(process.argv[3]));
const audited=frozen.matches.map(audit);
const audits=audited.map(row=>{
 const [h,a]=settled.results.find(r=>r.id===row.id).score,d=h-a,w=W[cl(d)],j=J[cl(d+row.line)],g=h+a>=7?'7+':String(h+a);
 return {...row,actual:{w,j,g,score:h+':'+a},hit:[row.raw.wdl[0]===w,row.raw.wdl.includes(w),row.olc_w.includes(w),row.raw.jc[0]===j,row.raw.jc.includes(j),row.baseline_hand.includes(j),row.emc_hand.includes(j),row.raw.goals.slice(0,2).includes(g),row.raw.goals.includes(g),row.raw.scores.includes(h+':'+a)],handLoss:[ll(row.j,cl(d+row.line)),ll(row.j2,cl(d+row.line)),br(row.j,cl(d+row.line)),br(row.j2,cl(d+row.line))]};
});
const mean=(a,k)=>s(a.map(x=>x.handLoss[k]))/a.length;
const summary={counts:audits[0].hit.map((_,i)=>audits.filter(a=>a.hit[i]).length),labels:['Outcome Top1','published Outcome Top2','OLC Outcome Top2','published JC Top1','published JC Top2','Q JC Top2','EMC Q JC Top2','Goal Top2','Goal Top3','Score Top3'],
   emc_eligible:audits.filter(a=>a.emc).map(a=>a.id), emc_changed_pick:audits.filter(a=>String(a.baseline_hand)!==String(a.emc_hand)).map(a=>a.id),
   all_hand_scores:[0,1,2,3].map(k=>mean(audits,k)),eligible_hand_scores:[0,1,2,3].map(k=>mean(audits.filter(a=>a.emc),k)),
   olc_eligible:audits.filter(a=>a.olc).map(a=>a.id),wfc_block:audits.filter(a=>!a.gate).map(a=>[a.id,a.hit[0]]),tail_candidate_exposure:audits.filter(a=>a.tailActive).map(a=>a.id),
   same_price_negative_EV:audits.filter(a=>a.rejectEV).length};
fs.writeFileSync(process.argv[4],JSON.stringify({summary,audits},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify(summary));

