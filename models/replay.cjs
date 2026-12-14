// Unmodified archived executor, each numerical failure stays in the ledger.
// For retrospective SP pages only, the guard date is the sales day,
// not a claim a quote was published at midnight.
const {match}=require('../research/R6321_20261210_research/model.cjs');
const fs=require('fs');
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const rows=input.map(({cutoff,...row})=>{
  try {
    let out=match(row,cutoff);
    return {q:out.q,rank:out.rank,ht:out.ht};
  } catch(e) { return {error:String(e)}; }
});
process.stdout.write(JSON.stringify(rows));
