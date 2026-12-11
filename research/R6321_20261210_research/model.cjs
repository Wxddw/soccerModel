
const fs = require('node:fs');
const assert = require('node:assert/strict');
const sum=a=>a.reduce((x,y)=>x+y,0);
const div=(a,b)=>a.map(x=>x/b);
const devig=a=>{assert.ok(a.every(x=>Number.isFinite(x)&&x>1));const b=a.map(x=>1/x);return div(b,sum(b));};
const cls=d=>d>0?0:d===0?1:2;
const names=['胜','平','负'];
const jt=['让胜','让平','让负'];
const top=(p,n)=>p.map((v,i)=>({i,v})).sort((a,b)=>b.v-a.v||a.i-b.i).slice(0,n).map(x=>x.i);
function poisson(l,n){const a=[Math.exp(-l)];for(let i=1;i<n;i++)a.push(a[i-1]*l/i);return a;}
function bin(n,f){const a=[(1-f)**n];for(let i=1;i<=n;i++)a.push(a[i-1]*(n-i+1)/i*f/(1-f));return a;}
function group(c,n,f,q){const z=Array(n).fill(0);c.forEach((x,i)=>z[f(x)]+=q[i]);return z;}
function match(r,cutoff){
  assert.ok(Date.parse(cutoff)<Date.parse(r.kickoff));
  assert.ok([0,3].includes(r.w.length)&&r.j.length===3&&r.g.length===8&&r.hf.length===9&&r.score.length===31&&Number.isInteger(r.line)&&r.line!==0);
  const n=31, c=Array.from({length:n*n},(_,i)=>{const h=Math.floor(i/n), a=i%n, d=h-a;return {h,a,d,w:cls(d),j:cls(d+r.line),g:Math.min(h+a,7)};});
  const w=devig(r.w.length?r.w:r.e.map(a=>a[1])), j=devig(r.j), g=devig(r.g), sc=devig(r.score.map(x=>x[1]));
  const m=new Map(r.score.map((x,i)=>[x[0],i]));assert.equal(m.size,31);
  const scGroup=x=>m.get(x.h+':'+x.a)??m.get(names[x.w]+'其它');
  const mu=sum(g.map((p,i)=>p*(i===7?7.6:i))), skew=Math.max(.15,Math.min(.85,.5+.46*(w[0]-w[2])));
  const pH=poisson(mu*skew,n),pA=poisson(mu*(1-skew),n);
  const seed=c.map(x=>pH[x.h]*pA[x.a]); const scMass=group(c,31,scGroup,seed);
  let q=c.map((x,i)=>seed[i]*sc[scGroup(x)]/scMass[scGroup(x)]);
  // Distinct exact-margin buckets; the reserved WDL mass stays fixed.
  // Both JC models share a saturated bucket covering non-favourite outcomes.
  const s=r.line<0?0:2, exact=1, other=2-s;
  const targetJ=j.slice();
  [targetJ[s],targetJ[exact]]=div([j[s]*w[s],j[exact]*w[s]],j[s]+j[exact]+Math.max(0,j[other]-(1-w[s])));
  // Equivalent to preserving the ratios of "cover / exact / narrow win"
  // within the team that gives the handicap, whenever the raw markets are compatible.
  targetJ[other]=1-targetJ[s]-targetJ[exact];
  const cons=[[w,x=>x.w],[g,x=>x.g],[targetJ,x=>x.j]];
  const error=()=>Math.max(...cons.flatMap(([t,f])=>group(c,t.length,f,q).map((v,i)=>Math.abs(v-t[i]))));
  let it=0;for(;it<4000&&error()>1e-10;it++)for(const [t,f] of cons){const actual=group(c,t.length,f,q);q=q.map((v,i)=>actual[f(c[i])]>0?v*t[f(c[i])]/actual[f(c[i])]:0);}
  assert.ok(error()<1e-8,'incompatible margins '+r.id);
  const rawH=devig(r.hf), ht=Array(9).fill(0), htCond=[];
  const bb=Array.from({length:n},(_,i)=>bin(i,.45));
  c.forEach((x,i)=>{const b=[0,0,0];for(let h=0;h<=x.h;h++)for(let a=0;a<=x.a;a++)b[cls(h-a)]+=bb[x.h][h]*bb[x.a][a];htCond.push(b);b.forEach((v,k)=>ht[k*3+x.w]+=v*q[i]);});
  for(let k=0;k<3;k++)assert.ok(Math.abs(w[k]-ht[k]-ht[k+3]-ht[k+6])<1e-8);
  const scores=top(q,3).map(i=>[c[i].h+':'+c[i].a,q[i]]);
  const fullHt=ht.map((p,i)=>[names[Math.floor(i/3)]+names[i%3],p]);
  const margins=Object.fromEntries([-3,-2,-1,0,1,2,3].map(d=>[d===-3?'-3及以下':d===3?'+3及以上':String(d),sum(q.filter((_,i)=>(d===-3?c[i].d<=d:d===3?c[i].d>=d:c[i].d===d)))]));
  const goal=top(g,8), w2=top(w,2);const otherWin=w2[0]===0?2:0;
  const olc=w2[0]!==1&&w2[1]===otherWin&&Math.abs(w[0]-w[2])<=.05&&scores[0][0]==='1:1';
  const rawHand=top(j,2);const hand=top(targetJ,2);
  const ranking={
    w: (r.w.length?(olc?[w2[0],1]:w2):[]).map(i=>names[i]),
    j: [...new Set([...hand,...rawHand])].map(i=>jt[i]),
    g: goal.slice(0,3).map(i=>i===7?"7+":String(i)),
    score:scores, ht:top(ht,2).map(i=>fullHt[i][0]), htMarket:top(rawH,2).map(i=>fullHt[i][0]),
    raw_goal:goal.slice(0,3).map(i=>i===7?'7+':String(i)),raw_outcome:w2.map(i=>names[i]),raw_handicap:rawHand.map(i=>jt[i]),
  };
  // 6/7+ may be a broad distribution tail, but no high-tail CORE exists in FR.
  let audit={version:'R6.3.21 rules research reference only',official_wdl_available:!!r.w.length,wdl_source:r.w.length?'zgzcw JC proxy':'SB Asian-page 1X2 only',w,j_raw:j,j_matrix:targetJ,g,ht:fullHt,margin:margins,rank:ranking,olc,hardlock_max_abs_error:error(),fitted_iterations:it,
    late:'EVIDENCE_INCOMPLETE_NOT_ACTIVATED',low_tail:'CONVERSION_EVIDENCE_INCOMPLETE_NOT_ACTIVATED',high_tail_core:false,formal_grant:null,stake_u:0};
  return {...audit,q_size:n,q:q.map((_,i)=>i%n===0?q.slice(i,i+n):null).filter(Boolean),ht_cond:htCond};
}
if(require.main===module){
 const d=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
 const output=d.matches.map(r=>({id:r.id,...match(r,d.cutoff_hkt)}));
 fs.writeFileSync(process.argv[3],JSON.stringify(output,null,2)+'\n',{flag:'wx'});
}
module.exports={match,devig,top};

