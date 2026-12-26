import {expect,it} from 'vitest'
import {template,wire,stepIssue,skippedReason,clone,insertionAdvice} from './graph'
import {insertBusiness} from './canvasHttp'
import {workflowChanges,renameResult} from './workflowChanges'

it('改名同步计算，重名不覆盖，版本对比显示公式和汇合字段变化',()=>{
 const before={nodes:[],edges:[],alternate_id:'other',
   merge_fields:[{name:'库存',primary:'a.free',alternate:'b.free'}],
   calculations:[{name:'差额',left:'需求',right:'库存',operation:'subtract'}]}
 const after=clone(before)
 expect(renameResult(after,after.merge_fields[0],'差额')).toContain('已使用')
 expect(after).toEqual(before)
 renameResult(after,after.merge_fields[0],'现存数量')
 expect(after.calculations[0].right).toBe('现存数量')
 const diff=workflowChanges(before,after).join(' ')
 expect(diff).toContain('需求 减去 现存数量')
 expect(diff).toContain('移除汇合结果')
 after.calculations[0].operation='add'
 expect(workflowChanges(before,after).join(' ')).toContain('需求 加上 现存数量')
 expect(workflowChanges(after,clone(after))).toEqual([])
})

it.each(['expense','ticket','ledger','directory'])('完整的 %s 模板不显示错误修复提示',kind=>{
 const {graph:g}=template(kind)
 wire(g,{binding_id:'test',resource:{id:'a'}},'published','reviewer')
 expect(g.nodes.map(n=>stepIssue(g,n)).filter(Boolean)).toEqual([])
})
it('费用单分支区分无需复核、等待复核与共享终点',()=>{
 const {graph:g}=template('expense')
 wire(g,{},'','reviewer')
 const trace={n4:{port:'no'},n6:{status:'已结束'}}
 expect(skippedReason(g,trace,'n5')).toContain('核对通过且未超额')
 expect(skippedReason(g,trace,'n6')).toBe('')
 expect(skippedReason(g,{n4:{port:'yes'},n5:{status:'待复核'}},'n6')).toContain('等待人工复核')
})
it('步骤缺少出口、循环、起点不可达均指明修复方法',()=>{
 const {graph:g}=template('ledger')
 g.edges=[]
 expect(stepIssue(g,g.nodes[0])).toContain('选择下一步')
 expect(stepIssue(g,g.nodes[1])).toContain('无法到达')
 g.edges.push(['n1','next','n1'])
 expect(stepIssue(g,g.nodes[0])).toContain('循环')
})
it('同一采购方案的查看提示不改变连线、版本或操作',()=>{
 const edit=template('blank')
 insertBusiness(edit,{id:'purchase',revision:3,graph:{steps:[{id:'stock'},{id:'buy',write:true}],condition:{left:'stock.qty'}}})
 const before=clone(edit)
 const check=edit.graph.nodes.find(n=>n.type==='http.check')
 const write=edit.graph.nodes.find(n=>n.type==='http.write')
 expect(skippedReason(edit.graph,{[check.id]:{port:'no'}},write.id)).toContain('不满足条件')
 for(const n of edit.graph.nodes)expect(stepIssue(edit.graph,n)).toBe('')
 expect(edit).toEqual(before)
})

it('只提供当前位置可插入的步骤，分支和锁定的业务说明原因',()=>{
 const {graph:g}=template('expense')
 expect(insertionAdvice(g,g.nodes[0]).reason).toContain('已有')
 expect(insertionAdvice(g,g.nodes[3]).reason).toContain('两条去向')
 g.nodes.splice(1,1)
 expect(insertionAdvice(g,g.nodes[0]).reason).toContain('解除')
 g.edges=[]
 expect(insertionAdvice(g,g.nodes[0]).type).toBe('expense.convert')
 expect(insertionAdvice({...g,plan_id:'approved'},g.nodes[0]).reason).toContain('锁定业务版本')
})
