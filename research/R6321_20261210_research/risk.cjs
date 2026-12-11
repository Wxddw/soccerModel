
'use strict';
// Sizing only. Research execution never calls a betting API.
function risk({price,pLower,independent,available,passCore,lowEdgeBuffer=0,
               fraction=.25,drawdown=0,drawdownStop=.20,perEventLimitU=NaN,
               remainingDailyU=NaN,capitalU=NaN}){
  if(!available||!passCore)return {recommended_u:0,status:'CORE_OR_MARKET_BLOCK'};
  if(!independent||![price,pLower,lowEdgeBuffer,drawdown,fraction,drawdownStop,perEventLimitU,remainingDailyU,capitalU].every(Number.isFinite)||
     price<=1||pLower<=0||pLower>=1||lowEdgeBuffer<0||fraction<0||fraction>1||drawdown<0||
     drawdownStop<=0||drawdownStop>1||Math.min(perEventLimitU,remainingDailyU,capitalU)<=0)
      return {recommended_u:0,status:'NO_CALIBRATED_INDEPENDENT_INPUT'};
  const edge=pLower*price-1;
  if(edge<=lowEdgeBuffer)return {recommended_u:0,status:'EV_GATE',edge};
  const k=edge/(price-1);
  const damping=Math.max(0,1-drawdown/drawdownStop);
  return {recommended_u:Math.min(capitalU*k*fraction*damping,perEventLimitU,remainingDailyU),status:damping?'RESEARCH_ONLY':'DRAWDOWN_STOP',edge};
}
module.exports={risk};

