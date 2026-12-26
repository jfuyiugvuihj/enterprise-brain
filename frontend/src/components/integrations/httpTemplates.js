import {erpTemplates} from './erpTemplates'
export const labels={product:'商品编号',qty:'订购数量',price:'单价',free:'库存',code:'物料编码',label:'商品名称',socid:'供应商编号',ref_supplier:'原单号',product_type:'商品类型',source_no:'来源单号',number:'订单编号',sku:'物料编码',quantity:'订购数量',available:'可用库存',shortage:'缺货数量',id:'业务编号',amount:'金额',status:'处理状态',name:'名称'}
export const label=k=>labels[k?.split('.').at(-1)]||k
export const types={string:'文本（保留前导零）',number:'数字',integer:'整数',money:'金额（两位小数）',boolean:'是或否'}
export const operation=(id,name,method='GET',path='',inputs=[],outputs=[])=>({id,name,method,path,write:method!=='GET',format:'json',inputs,outputs,success_path:'',success_value:'',verify_path:'',idempotency_header:'',binding_id:''})
const field=(to,from,type='string')=>({to,from,type,required:true})
const out=(from,as,type='string')=>({from,as,type,required:true})
const single=(name,category,path,k,description)=>({name,category,description,steps:[operation('lookup',name,'GET',path+'/{number}',[field('path.number','input.number')],[out('body.'+k,k)])],condition:{},sample:{number:'0018'}})
const templateKeys={
 '订单缺货提醒':'shortage','查询可用库存':'stock',
 'Dolibarr 客户订单转 Odoo 询价':'doli-odoo','Odoo 销售明细转 Dolibarr 采购':'odoo-doli'
}
const baseTemplates=[
{name:'订单缺货提醒',description:'查订单和库存，缺货时交给采购复核。示例订购 8 件，库存 3 件，需补 5 件。',category:'订单',steps:[
operation('order','查询销售订单','GET','/api/orders/{number}',[field('path.number','input.number')],[out('body.data.sku','sku'),out('body.data.quantity','quantity','integer')]),
operation('stock','查询可用库存','GET','/api/stock/{sku}',[field('path.sku','order.sku')],[out('body.available','available','integer')]),
{...operation('buy','登记缺货提醒','POST','/api/purchase/shortages',[field('body.number','input.number'),field('body.sku','order.sku'),{to:'body.shortage',type:'integer',required:true,op:'subtract',args:['order.quantity','stock.available']}],[out('body.data.id','id')]),verify_path:'/api/purchase/receipt',idempotency_header:'Idempotency-Key'}
],condition:{left:'stock.available',op:'lt',right:'order.quantity'},sample:{number:'SO-1042'}},
single('查询可用库存','库存','/api/stock','available','例：输入物料 0018，查看所在仓的可用库存。只查询，不创建采购单。'),
single('查询客户状态','客户','/api/customers','status','输入客户编号查看状态，不传联系方式。'),
single('查询工单进度','工单','/api/tickets','status','凭工单编号读取进度，不修改工单。'),
single('查询费用金额','费用','/api/expenses','amount','按报销单号读取金额，需先确认币种与单位。'),
...erpTemplates]
export const templates=baseTemplates.map(t=>{
 const erp=erpTemplates.includes(t),stock=t.category==='库存'
 const group=({客户:'客服',工单:'客服',费用:'财务'})[t.category]||'采购'
 const write=t.steps.some(s=>s.write)
 return {...t,template_key:templateKeys[t.name]||'',template_version:templateKeys[t.name]?2:0,group,software:erp?'Odoo 与 Dolibarr':stock?'企业库存接口':'通用接口示例',
   version:erp?'19 与 21.0.4':'以企业接口说明为准',audience:group+'人员',
   readWrite:write?'查订单和库存，复核后写入':'只读查询',
   limits:erp?'默认只处理一行。多行请先申请整单权限并核对报价。':'先核对授权和字段，再试运行。',
   exampleOnly:!erp&&!stock}
})
export const serviceTemplates=[
 ['ticket','客服','给工单添加内部建议','Zammad 与本地制度助手','已验证 Zammad 7.3.1','查制度，复核后写内部备注','只处理授权组的新来信，不直接回复客户。','业务流程','例：为客户的报销问题拟一条带制度依据的建议。'],
 ['expense','财务','费用预审','企业费用系统','按获批表单','查发生日制度，异常交人复核','只支持人民币市内交通费，不会付款。','业务流程','例：报销 160 元，限额 150 元，交复核人核对超出的 10 元。'],
 ['ledger','财务','核对部门收支','PostgreSQL 或 MySQL','只读视图','只读本部门台账','限已授权的部门和日期范围。','经营助手','例：收入 125 元，支出 25.70 元，结余 99.30 元。'],
 ['directory','行政','同步指定目录','Nextcloud 或共享目录','已验证 Nextcloud 33.0.12','读指定文件，更新本地知识库','只同步授权范围内的文件，不修改原件。','目录同步','例：将指定目录中的新制度同步到资料中心。']
].map(([task,group,name,software,version,readWrite,limits,panel,description])=>({
 task,group,name,software,version,readWrite,limits,panel,description,audience:group+'人员'
}))
