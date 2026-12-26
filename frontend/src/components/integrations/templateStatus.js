const resultLabels={failed:'最近执行失败',completed:'已完成',written:'已写入内部备注',pending:'写入待核实',
 received:'已接收',prechecked:'已预审',manual_review:'需人工复核',unknown:'写回待核实',
 superseded:'已被新修订替代'}
function recentText(recent){
 if(!recent)return '当前版本尚无可核实的使用记录'
 const date=new Date(recent.at)
 if(!validRecord(recent))return '使用时间或版本暂无法核实'
 const parts=[recent.name, '第 '+recent.version+' 版', date.toLocaleString('zh-CN'),
   resultLabels[recent.state]||'状态待核实']
 if(recent.count!=null)parts.push('当前可用文件 '+recent.count+' 份')
 return parts.filter(Boolean).join(' · ')
}

function validRecord(r){
 return r?.at && Number.isFinite(Date.parse(r.at)) && Number.isInteger(r.version) && r.version>0
}
const success={ticket:'written',expense:'prechecked',directory:'completed',ledger:'completed'}
export function serviceStatus(key,health){
 const status=health[key]
 if(status==='failed')return {state:'暂时无法核实',last:'请稍后重试。'}
 if(status==='check'){
   const issue=health[key+'_recent']
   const detail=issue?.state==='failed'?recentText(issue)+'。':''
   return {state:'已连接待核对',last:detail+'请进入向导重新核对来源和授权。'}
 }
 if(status==='configured')return {state:'已连接待核对',last:'已有来源，请先启用同步。'}
 if(status!=='enabled')return {state:'需要连接',last:'请进入向导核对授权。'}
 const recent=health[key+'_recent']
 const state=validRecord(recent)&&success[key]===recent.state?'本企业可用':
   ['pending','unknown'].includes(recent?.state)?'有单待核实':'已连接待核对'
 return {state,last:recentText(recent)}
}
