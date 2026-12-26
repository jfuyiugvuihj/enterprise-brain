import {it,expect} from 'vitest'
import {createSSRApp, h} from 'vue'
import {renderToString} from 'vue/server-renderer'
import ReceiptProgress from './ReceiptProgress.vue'
import {receiptSteps, reconciliationText} from './receiptSteps'

function caseData(){
 const writes=['甲','乙','丙'].map(node=>({node,system:node+'采购',operation:'建立草稿',
   names:{supplier:node+'厂'},fields:{body:{secret:'不可导出',price:916.2}}}))
 return {revision:4,state:'unknown',preview:{writes,values:{order:{number:'SO-028'},
   input:{number:'内部标识'}},receipts:{甲:{id:'P-51'}}},
   receipts:[{node:'乙',state:'sending'}],verifiable:[]}
}
function render(detail,reviewable){
 return renderToString(createSSRApp({render:()=>h(ReceiptProgress,{detail,reviewable})}))
}
it('甲沿用早先回执，乙未确认，丙不能提前重发',async()=>{
 const review=caseData()
 expect(receiptSteps(review).map(r=>r.status)).toEqual(['对方已确认','待核实','等上一步核实'])
 const html=await render(review,true)
 expect(html).toContain('已确认 1 / 3')
 expect(html).toContain('下载人工核对清单')
 expect(html).not.toContain('查询对方记录')
 const text=reconciliationText(review)
 for(const phrase of ['SO-028','甲厂','P-51','乙厂','待核实','丙厂','等上一步核实'])expect(text).toContain(phrase)
 expect(text).not.toMatch(/不可导出|内部标识|916|secret|https?:/)
})
it.each(['returned','changed'])('部分成功后 %s 仍保留回执并提供对账清单',async state=>{
 const review={...caseData(),state,receipts:[]}
 const html=await render(review,true)
 expect(html).toContain('不能自动撤回')
 expect(html).toContain('下载人工核对清单')
 expect(html).toContain('P-51')
 expect(html).not.toContain('本次未发送')
})
it('复核人才能查证，未登记也不当作已确认',async()=>{
 const review=caseData()
 review.verifiable=['乙']
 const button=/<button[^>]*>查询对方记录<\/button>/
 const viewer=await render(review,false)
 expect(viewer).toContain('请联系复核人查询对方记录')
 expect(viewer).not.toMatch(button)
 expect(await render(review,true)).toMatch(button)
 review.retry_node='乙'
 expect(receiptSteps(review)[1]).toMatchObject({status:'已查证未登记',completed:false})
 review.receipts[0]={node:'乙',state:'confirmed',result:{id:987}}
 review.state='waiting'
 expect(receiptSteps(review).map(r=>r.status)).toEqual(['对方已确认','对方已确认','待复核'])
 expect(await render(review,true)).not.toContain('查询对方记录')
})
it('未拿到真实编号不推断对方成功',()=>{
 const review=caseData()
 review.state='confirmed'
 review.receipts=[{node:'乙',state:'confirmed',result:{id:''}}]
 expect(receiptSteps(review).map(r=>r.completed)).toEqual([true,false,false])
})
