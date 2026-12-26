<script setup>
import {inject} from 'vue'
const departmentName=inject('integrationDepartmentName',key=>key)
import {quoteDescription} from './purchaseSystems'
import {ref,computed,watch} from 'vue'
const props=defineProps({singleSystem:Boolean,departmentsAllowed:Array,initialAccess:String,expired:Function,certificates:Array,clientCertificates:Array,apps:Array,steps:Array,targets:Array,me:String,roles:Array,offset:String})
const emit=defineEmits(['send','change','close','grant'])
const appsAllowed=computed(()=>props.apps
 .filter(a=>a.allowed_actions.includes('http.connect')&&a.enabled!==false)
 .map(a=>({...a,allowed_departments:(a.allowed_departments||[]).filter(d=>props.departmentsAllowed.includes(d))}))
 .filter(a=>a.allowed_departments.length))
const picked=ref([]),limit=ref(1)
const directories={odoo_order:'Odoo 销售单和行商品、数量',odoo_supplier:'Odoo 供应商名称',odoo_product:'Odoo 商品名称、编码及单位',doli_order:'Dolibarr 客户订单编号',doli_supplier:'Dolibarr 供应商名称与代码'}
const form=ref({purchase_limit:1,quote_until:'',directories:[],name:'',origin:'',app_id:'',department:'',auth:'bearer',credential:'',header:'X-API-Key',ca:'',cert:'',key_file:'',client_id:'',token_path:''})
const preset=ref('')
const endpoints={
  odoo:['/json/2/sale.order.line/read','/json/2/product.product/read','/json/2/purchase.order/create'],
  dolibarr:['/api/index.php/orders/{id}','/api/index.php/products/{id}','/api/index.php/products/ref/{ref}','/api/index.php/supplierorders']
}
const detected=computed(()=>props.singleSystem&&props.steps.length&&Object.keys(endpoints).find(k=>props.steps.every(s=>endpoints[k].includes(s.path))))
const erp=computed(()=>(detected.value||props.steps.some(s=>s.id==='purchase'&&s.write))&&props.steps.every(s=>Object.values(endpoints).some(paths=>paths.includes(s.path))))
const scopedSteps=computed(()=>preset.value?props.steps.filter(s=>!/^supplier_[1-4]$/.test(s.id)&&endpoints[preset.value].includes(s.path)):props.steps)
const buying=computed(()=>scopedSteps.value.some(s=>s.write))
const grants=computed(()=>preset.value==='odoo'?(buying.value?['odoo_supplier','odoo_product']:['odoo_order']):['doli_'+(buying.value?'supplier':'order')])
const vendor=ref(''),price=ref(''),codes=ref(''),startDate=ref(''),currency=ref('CNY'),tax=ref('0')
const contract=ref(''),company=ref(''),receiptType=ref(''),currencyId=ref(''),warehouse=ref('')
const scopedQuote=computed(()=>preset.value&&buying.value&&form.value.purchase_limit>1&&codes.value.trim())
const quoteFields=computed(()=>scopedSteps.value.find(s=>s.write)?.inputs.filter(x=>x.op==='fixed')||[])
const vendorKey=key=>['body.socid','body.vals_list[0].partner_id'].includes(key)
const priceKey=key=>['body.lines[0].subprice','body.vals_list[0].order_line[0][2].price_unit'].includes(key)
function fixed(input){
 if(scopedQuote.value&&input.to==='body.lines[0].tva_tx')return tax.value
 if(preset.value&&vendorKey(input.to))return vendor.value
 if(preset.value&&priceKey(input.to))return price.value
 return input.options.value
}
function usePreset(name){
 if(name===preset.value)return
 if((form.value.origin||form.value.credential)&&!window.confirm('切换软件会清空当前地址和登录凭据，继续吗？'))return
 contract.value=company.value=receiptType.value=currencyId.value=warehouse.value=''
 preset.value=name;codes.value=startDate.value='';tax.value='0';currency.value='CNY'
 const isDoli=name==='dolibarr'
 const auth=isDoli?'api_key':'bearer'
 const label=isDoli?'Dolibarr':'Odoo'
 const app=appsAllowed.value.length===1?appsAllowed.value[0]:null
 Object.assign(form.value,{name:name?label+(buying.value?' 采购':' 销售库存'):'',origin:'',credential:'',auth,
  header:isDoli?'DOLAPIKEY':'X-API-Key',cert:'',ca:'',key_file:'',client_id:'',token_path:'',directories:[],
  purchase_limit:1,quote_until:'',app_id:app?.app_id||'',department:app?.allowed_departments.length===1?app.allowed_departments[0]:''})
 picked.value=name?scopedSteps.value.map(s=>s.id):[]
 vendor.value=quoteFields.value.find(x=>vendorKey(x.to))?.options.value||''
 price.value=quoteFields.value.find(x=>priceKey(x.to))?.options.value||''
}
if(detected.value)usePreset(detected.value)
const departments=computed(()=>appsAllowed.value.find(a=>a.app_id===form.value.app_id)?.allowed_departments||[])
const permissions=computed(()=>scopedSteps.value.filter(s=>picked.value.includes(s.id)).map(s=>({constants:Object.fromEntries(s.inputs.filter(x=>x.op==='fixed').map(x=>[x.to,fixed(x)])),path:s.path,method:s.method,write:s.write,clearance:limit.value,levels:Object.fromEntries([...s.inputs.map(r=>[r.to,r.level||1]),...s.outputs.map(r=>[r.from,r.level||1])]),record_path:s.record_path||'',absent_field:s.absent_field||'',absent_value:s.absent_value||'',verify_path:s.verify_path||'',fields:[...(s.absent_field?[s.absent_field]:[]),...(props.offset&&s===props.steps[0]?['query.'+props.offset]:[]),...s.inputs.map(r=>r.to),...s.outputs.map(r=>r.from),...(s.success_path?[s.success_path]:[]),...(s.cursor_field?[s.cursor_field,'query.'+s.cursor_param]:[])]})))
const rotation=ref(''),secret=ref('')
const identityLabel=file=>file.name.replace(/[.]crt$/,'')+' · 有效至 '+new Date(file.valid_until).toLocaleDateString('zh-CN')
function resetAuth(){
 Object.assign(form.value,{cert:'',key_file:'',credential:'',client_id:'',token_path:''})
}
const filter=ref(''),accessMode=ref(props.initialAccess||''),scope=ref('')
const expired=t=>props.expired(t)
function status(t){
 if(expired(t))return '授权已过期'
 return ({active:'已授权',pending:'等待另一位管理员审批',revoked:'已撤销'})[t.state]
}
const filterDepartments=computed(()=>[...new Set(props.targets.map(t=>t.department))])
const filtered=computed(()=>props.targets.filter(t=>{
 const canWrite=t.config.permissions.some(r=>r.write)
 return (!scope.value||scope.value===t.department)&&
   [t.name,departmentName(t.department),props.apps.find(a=>a.app_id===t.app_id)?.app_name].join(' ').toLowerCase().includes(filter.value.trim().toLowerCase())&&
   (!accessMode.value||({read:!canWrite,write:canWrite,expired:expired(t),pending:t.state==='pending'})[accessMode.value])
}))
watch([filter,scope,accessMode],()=>{rotation.value=secret.value=''})
function clearSearch(){filter.value=scope.value=accessMode.value=''}

function submit(){
 clearSearch()
 const scope=scopedQuote.value?{quote_from:startDate.value,quote_currency:currency.value,quote_codes:codes.value.trim().split(/[，,、\s]+/).filter(Boolean)}:{}
 if(scopedQuote.value){
   scope.quote_contract=contract.value
   if(preset.value==='odoo')Object.assign(scope,{odoo_company:company.value||null,odoo_receipt_type:receiptType.value||null,
     odoo_currency:currencyId.value||null,stock_warehouse:warehouse.value})
 }
 emit('send',{...form.value,...scope,permissions:permissions.value})
 form.value.credential='';form.value.directories=[];form.value.purchase_limit=1;form.value.quote_until=''
}
</script>
<template>
<div>
 <div class="line"><h2>系统授权</h2><button @click="$emit('close')">返回原步骤</button></div>
 <p>只开放勾选的操作和字段。另一位管理员批准后，授权最长有效 90 天。证书更早到期时以证书为准。更换凭据后需要重新授权和预演。</p>
 <div v-if="targets.length" class="grid">
  <label>查找软件<input v-model="filter" type="search" placeholder="输入软件或应用名称"></label>
  <label>筛选部门<select v-model="scope"><option value="">全部部门</option><option v-for="d in filterDepartments" :key="d" :value="d">{{departmentName(d)}}</option></select></label>
  <label>用途与状态<select v-model="accessMode"><option value="">全部授权</option><option value="read">只读查询</option><option value="write">包含写入</option><option value="pending">等待审批</option><option value="expired">授权已过期</option></select></label>
 </div>
 <p v-if="targets.length&&!filtered.length">没有匹配的软件。<button type="button" @click="clearSearch">清除筛选</button></p>
 <article v-for="t in filtered" :key="t.id">
 <div class="line"><b>{{t.name}} · {{departmentName(t.department)}}</b><span :class="{overdue:expired(t)}">{{status(t)}} {{t.expires_at?.slice(0,10)}}</span></div>
 <p>{{t.config.permissions.filter(r=>!r.write).length}} 项查询 · {{t.config.permissions.some(r=>r.write)?'写入需再次复核':'只读，不允许写入'}} · {{apps.find(a=>a.app_id===t.app_id)?.app_name}}</p>
 <p v-if="expired(t)" role="status">当前不能查询或写入。请更新凭据，交给另一位管理员审批，再回到业务草稿预演。</p>
 <p v-else-if="t.state==='pending'&&me===t.owner_id">请另一位有审批权限的管理员打开系统授权。本账号不能批准自己的申请。</p>
 <p v-if="t.tested_at">上次成功读取 {{new Date(t.tested_at).toLocaleString()}}，写入另行复核。</p>
 <p v-else-if="t.state==='active'&&!expired(t)">尚未完成首次读取，请返回业务草稿预演。</p>
 <p v-if="t.state==='pending'&&me!==t.owner_id">{{t.config.origin}} · {{t.config.auth}} {{t.config.token_path}}</p>
 <p v-if="t.config.auth==='mtls'">双向证书 · {{t.config.cert}}<template v-if="t.config.valid_until"> · 证书有效至 {{new Date(t.config.valid_until).toLocaleDateString('zh-CN')}}</template></p>
 <p v-if="t.config.purchase_limit===1&&targets.some(other=>other.id!==t.id&&other.name===t.name)" class="tip">仅处理单行，请核对使用范围。</p>
 <p v-if="t.config.purchase_limit>1" class="tip">整单采购 · 最多 {{t.config.purchase_limit}} 行，允许读取整单并按核准的相同字段逐行处理。<span v-if="t.config.quote_until&&!t.config.quote_codes?.length">单价有效至 {{t.config.quote_until}}，按默认仓、件、同一供应商和统一报价办理。</span></p>
 <p v-if="t.config.quote_codes?.length">{{quoteDescription(t)}}。请核对收货仓、采购组织和币种。</p>
 <p v-if="t.config.directories?.length">可查找 {{t.config.directories.map(k=>directories[k]).join('、')}}</p>
 <details :open="t.state==='pending'&&me!==t.owner_id"><summary>核对接口和授权字段</summary>
 <p v-if="t.state!=='pending'||me===t.owner_id">{{t.config.origin}} · {{t.config.auth}} {{t.config.token_path}}</p>
 <p v-for="r in t.config.permissions" :key="r.path">{{r.write?'写入':'读取'}} {{r.method}} {{r.path}} · {{r.fields.map(f=>f+'（'+(r.levels?.[f]||1)+'级）').join('、')}} {{Object.entries(r.constants||{}).map(([k,v])=>k+' 固定为 '+v).join('，')}} · 最高 {{r.clearance||1}} 级 {{r.record_path}} {{r.absent_field?'查证为 '+r.absent_value+' 时允许一次补发':''}} {{r.verify_path?'查证 '+r.verify_path:''}}</p></details>
 <div class="line">
 <button class="primary" v-if="roles?.includes('approve')&&t.state==='pending'&&me!==t.owner_id" @click="$emit('change',t,'approve')">批准上述范围</button>
 <button v-if="roles?.includes('approve')&&t.state!=='revoked'" @click="$emit('change',t,'revoke')">撤销授权</button>
 <button :class="{primary:expired(t)}" v-if="roles?.includes('configure')&&rotation!==t.id" @click="rotation=t.id;secret=''">更新凭据</button>
 <template v-if="rotation===t.id">
  <template v-if="t.config.auth==='mtls'">
   <label>更新客户端证书<select v-model="secret">
    <option value="">选择待审批的证书</option>
    <option v-for="file in clientCertificates" :key="file.name" :value="file.name">{{identityLabel(file)}}</option>
   </select></label>
   <p v-if="!clientCertificates.length">请联系运维人员在本机配置有效证书和同名密钥。</p>
  </template>
  <input v-else type="password" autocomplete="new-password" v-model="secret" aria-label="新凭据"><button :disabled="!secret" @click="$emit('change',t,'rotate',secret);secret='';rotation=''">重新申请</button>
 <button @click="rotation=secret=''">取消更新</button></template>
 </div></article>
 <article v-if="steps.length">
 <h3>为此业务添加系统</h3>
 <p v-if="!departmentsAllowed.length" role="alert">账号尚未分配可用部门。请让组织管理员在账号与组织中分配部门，重新登录后再申请授权。</p>
 <p v-else-if="!appsAllowed.length">先到应用授权注册应用，勾选“内网接口连接”和使用部门。<button @click="$emit('grant')">前往应用授权</button></p>
 <form v-else @submit.prevent="submit">
 <template v-if="erp">
  <h4 v-if="detected">为 {{detected==='odoo'?'Odoo':'Dolibarr'}} 申请{{buying?'采购权限':'只读权限'}}</h4>
  <h4 v-else>正在申请哪套软件？</h4>
  <div v-if="!detected" class="line presets">
   <button v-for="[value,title] in [['odoo','Odoo'],['dolibarr','Dolibarr'],['','自定义设置']]" :key="value" type="button" :aria-pressed="preset===value" :class="{primary:preset===value}" @click="usePreset(value)">{{title}}</button>
  </div>
  <p v-if="preset" class="tip">{{buying?'用于建立采购草稿，发送前仍需复核。':'只读取销售订单和库存。'}}已带入登录方式和所需操作。请填写本企业地址和登录凭据。</p>
 </template>
 <div class="grid">
 <label>系统名称<input required v-model="form.name" placeholder="例如华东仓库"></label>
 <label>企业内网地址<input required v-model="form.origin" placeholder="https://warehouse.corp"></label>
 <label>应用身份<select required v-model="form.app_id" @change="form.department=''"><option value="">请选择</option><option v-for="a in appsAllowed" :key="a.app_id" :value="a.app_id">{{a.app_name}}</option></select></label>
 <label>允许部门<select required v-model="form.department"><option value="">请选择</option><option v-for="d in departments" :key="d" :value="d">{{departmentName(d)}}</option></select></label>
 <label v-if="!preset">认证方式<select v-model="form.auth" @change="resetAuth"><option v-for="(v,k) in {bearer:'访问令牌',basic:'用户名和密码',api_key:'接口密钥',oauth2:'OAuth 2.0 客户端',mtls:'双向证书'}" :value="k" :key="k">{{v}}</option></select></label>
 <label v-if="form.auth!=='mtls'">登录凭据<input type="password" autocomplete="new-password" required v-model="form.credential" :placeholder="form.auth==='basic'?'用户名:密码':'提交后不再显示'"></label>
 <label v-if="!preset&&form.auth==='api_key'">密钥请求头<input v-model="form.header"><small>使用系统提供的 X- 开头字段，Dolibarr 请填 DOLAPIKEY。</small></label>
 <template v-if="form.auth==='oauth2'"><label>客户端标识<input required v-model="form.client_id"></label><label>获取令牌的路径<input required v-model="form.token_path"></label></template>
 <label>企业信任证书（可选）<select v-model="form.ca"><option value="">使用系统信任证书</option><option v-for="file in certificates" :key="file">{{file}}</option></select></label>
 <div v-if="form.auth==='mtls'">
   <label>客户端证书<select required v-model="form.cert">
    <option value="">选择本企业的证书</option>
    <option v-for="file in clientCertificates" :key="file.name" :value="file.name">{{identityLabel(file)}}</option>
   </select></label>
   <p v-if="!clientCertificates.length" role="alert">没有可用的客户端证书。请联系运维人员在本机配置有效证书和同名密钥，再返回此页。</p>
   <p v-else>系统自动使用本机配套密钥，无需上传或粘贴。</p>
 </div>
 </div>
 <div class="grid" v-if="preset&&buying">
   <label>获准的供应商编号<input required pattern="[1-9][0-9]*" inputmode="numeric" v-model.trim="vendor" placeholder="由采购系统管理员提供"></label>
   <label>核准采购单价<input required type="text" pattern="[0-9]+([.][0-9]{1,2})?" inputmode="decimal" v-model.trim="price" placeholder="按采购系统的币种与单位"></label>
 </div>
 <label>允许处理的最高密级<select v-model="limit"><option v-for="n in 3" :key="n" :value="n">{{n}} 级</option></select></label>
 <h4>只申请这个系统提供的操作</h4>
 <label class="grant-step" v-for="s in scopedSteps" :key="s.id"><input type="checkbox" v-model="picked" :value="s.id">{{s.name}} · {{s.write?'写入':'读取'}}</label>
 <details v-if="!preset"><summary>核对各项操作的接口地址</summary>
  <p v-for="s in scopedSteps" :key="s.id">{{s.name}} · {{s.method}} {{s.path}}</p>
 </details>
 <div v-if="steps.some(s=>s.id==='purchase'&&s.write)">
 <label>每张销售单最多处理几行<input type="number" min="1" max="20" step="1" required v-model.number="form.purchase_limit"></label>
 <p>默认只处理一行。填写 2 到 20 即允许查询原单所有明细，按相同字段和固定报价逐行生成一张采购草稿。销售与采购系统均须获批。</p>
 <template v-if="preset&&buying&&form.purchase_limit>1">
  <label>适用物料编码（选填）<input v-model="codes" maxlength="1000" placeholder="例如 0018、0020，保留开头的零"></label>
  <small>按物料拆给不同供应商时，每份报价分别申请。留空时整单只能使用一家供应商。</small>
  <template v-if="scopedQuote">
   <div class="grid">
    <label>报价开始日期<input required type="date" v-model="startDate"></label>
    <label>报价币种<select v-model="currency"><option value="CNY">人民币</option><option v-if="preset==='odoo'" value="USD">美元</option><option v-if="preset==='odoo'" value="EUR">欧元</option></select></label>
    <label v-if="preset==='dolibarr'">未税单价适用税率（%）<input v-model="tax" required inputmode="numeric" pattern="[0-9]{1,3}"></label>
   </div>
   <label>核准合同或报价单号（选填）<input v-model.trim="contract" maxlength="64"></label>
   <details v-if="preset==='odoo'" :open="currency!=='CNY'"><summary>指定采购组织、收货仓或外币</summary>
    <p>按采购系统的设置填写。多币种拆单须为每份报价填写对应的币种编号。请由熟悉采购系统的管理员核对。</p>
    <div class="grid">
     <label>公司编号<input v-model.number="company" type="number" min="1"></label>
     <label>收货作业编号<input v-model.number="receiptType" type="number" min="1" :required="!!warehouse"></label>
     <label>销售系统仓库编号<input v-model.trim="warehouse" inputmode="numeric" pattern="[1-9][0-9]{0,8}" maxlength="9" placeholder="未分仓请留空"></label>
     <label>报价币种编号<input v-model.number="currencyId" :required="currency!=='CNY'" type="number" min="1"></label>
    </div>
   </details>
   <p>未指定币种编号时仅限采购系统默认币种，不换汇。{{preset==='odoo'?'税费由 Odoo 计算，请到询价单核实。':'单价不含税，每行税额四舍五入到分。'}}</p>
  </template>
 </template>
 <label v-if="form.purchase_limit>1&&permissions.some(p=>p.write)">核准报价有效至<input required type="date" v-model="form.quote_until"></label>
 </div>
 <label v-if="preset"><input type="checkbox" :checked="grants.every(k=>form.directories.includes(k))" @change="form.directories=$event.target.checked?[...grants]:[]">允许经授权的办理人按名称查找{{buying?(preset==='odoo'?'供应商和商品':'供应商'):'销售单'}}，无需输入内部编号</label>
 <details v-else><summary>允许按业务名称查找（可选）</summary>
 <p>只勾选这个系统可以提供的内容。使用该部门连接的办理人可查看以下目录。</p>
 <label v-for="(name,key) in directories" :key="key"><input type="checkbox" v-model="form.directories" :value="key">{{name}}</label>
 </details>
 <button class="primary" :disabled="!permissions.length||(form.auth==='mtls'&&!form.cert)||!!(preset&&buying&&Number(price)<=0)">提交授权申请</button></form>
 </article>
 <p v-else>需要添加系统时，请先从模板或草稿选择要授权的业务。</p>
</div>
</template>

<style scoped>
.grant-step{display:flex;align-items:center;gap:8px;min-height:44px;cursor:pointer}
.presets > button:first-child{margin-right:0}
.overdue{color:#962c20;background:#fff0ed;border-radius:6px;padding:4px 8px;font-weight:600}
</style>
