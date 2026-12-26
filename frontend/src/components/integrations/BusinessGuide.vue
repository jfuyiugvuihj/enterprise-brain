<script setup>
import {computed, nextTick, onMounted, ref, watch} from 'vue'
import {ArrowLeft, Check, CircleHelp} from 'lucide-vue-next'
import {UiButton} from '../ui'

const props=defineProps({kind:String, step:Number, blocked:String, busy:Boolean, department:String, failure:String})
defineEmits(['back','retry'])
const services={
 ticket:{title:'给工单添加内部建议',outcome:'先查本地制度。核对后可写入内部备注，不会发给客户。',source:'工单系统与同部门的知识助手',result:'回到原工单，在内部备注中查看建议和依据。'},
 ledger:{title:'核对部门收支',outcome:'按所选部门和日期汇总，只读取台账。',source:'已授权的部门台账',result:'启用后，部门员工从资料中心的经营数据页查看汇总。'},
 expense:{title:'费用预审',outcome:'用一笔示例费用核对制度。不会提交报销或自动付款。',source:'费用系统与已核对的表单',result:'启用后，新费用单按本部门制度预审，复核人可退回。'},
 directory:{title:'同步指定目录',outcome:'只读取选中的目录，不改动原件。确认启用后才开始同步。',source:'授权目录、所属部门和密级',result:'在此查看同步结果。暂停后，资料不再提供检索和下载。'}
}
const guide=computed(()=>services[props.kind])
const stages=computed(()=>props.kind==='directory'?['选择目录','核对范围','查看结果']:['选择软件','核对规则','预演'])
const heading=ref()
function toStart(){
 heading.value?.focus({preventScroll:true})
 heading.value?.closest('.guide')?.scrollIntoView({block:'start'})
}
onMounted(toStart)
watch(()=>props.step,()=>nextTick(toStart))
function handoff(){
 const lines=['请协助开通「'+guide.value.title+'」','交给系统管理员','所需资料为'+guide.value.source,
   props.department?'使用部门为'+props.department:'请与申请人确认使用部门',props.blocked,
   '请按该部门的授权范围处理，完成后通知申请人重新检查。不要在清单里填写口令或密钥。']
 const url=URL.createObjectURL(new Blob(['\uFEFF'+lines.join('\r\n')],{type:'text/plain;charset=utf-8'}))
 const link=document.createElement('a')
 link.href=url
 link.download=guide.value.title+'协助清单.txt'
 link.click()
 setTimeout(()=>URL.revokeObjectURL(url),1000)
}
</script>
<template>
  <div class="guide">
    <div class="guide-main">
      <button class="back" :disabled="busy" @click="$emit('back')"><ArrowLeft :size="16"/>返回业务列表</button>
      <h2 ref="heading" tabindex="-1">{{guide.title}}</h2>
      <p>{{guide.outcome}}</p>
      <ol aria-label="办理步骤">
        <li v-for="(label,i) in stages" :key="label" :aria-current="i===step?'step':undefined" :class="{passed:i<step}">
          <strong><Check v-if="i<step" :size="16" aria-label="已完成"/><template v-else>{{i+1}}</template></strong>{{label}}
        </li>
      </ol>
      <p role="status" v-if="busy">正在核对，请稍候…</p>
      <div class="need" v-else-if="failure||blocked">
        <strong :role="failure?'alert':'status'">{{failure||blocked}}</strong>
        <p v-if="!failure">可下载不含口令和密钥的清单，交给系统管理员。开通后在这里重新检查。</p>
        <div class="tools">
          <UiButton v-if="!failure" @click="handoff"><CircleHelp :size="16"/>下载协助清单</UiButton>
          <UiButton @click="$emit('retry')">重新检查</UiButton>
          <slot v-if="!failure" name="help"/>
        </div>
      </div>
    </div>
    <aside><b>需要准备</b><p>{{guide.source}}</p><b>结果在哪里</b><p>{{guide.result}}</p></aside>
  </div>
</template>
<style scoped>
.guide{scroll-margin-block-start:16px;display:grid;grid-template-columns:minmax(0,1fr) minmax(210px,27%);gap:24px;margin-bottom:14px}
.guide-main{min-width:0}
.back,.tools,li,li strong{display:flex;align-items:center;gap:8px}
.back{background:none;border:0;padding:6px 0;cursor:pointer;color:var(--brand,#235bea);font:inherit}
.guide h2{margin:8px 0 0;font-size:clamp(20px,2vw,24px);outline:none}
.guide p{margin:4px 0 12px}
ol{display:flex;padding:0;gap:12px;margin:22px 0 8px}
li{flex:1;color:var(--text-2);white-space:nowrap}
li:not(:last-child)::after{content:'';height:1px;background:var(--line);flex:1}
li strong{justify-content:center;border-radius:50%;height:26px;width:26px;border:1px solid var(--line)}
li[aria-current],li.passed{color:#235bea;font-weight:600}
li.passed svg{color:white;stroke:white}
li[aria-current] strong,li.passed strong{background:#235bea;color:white;border-color:#235bea}
aside,.need{background:var(--surface-2,#f4f7fc);border:1px solid var(--line);border-radius:12px;padding:16px}
.need{margin-top:16px}.need strong[role="status"]{color:var(--text-1)}.tools{flex-wrap:wrap}
aside p:last-child{margin-bottom:0}
@media(max-width:850px){.guide{grid-template-columns:minmax(0,1fr);gap:12px}aside{padding:10px 12px;font-size:13px}aside b{float:left;margin-right:8px}aside p{margin:0 0 4px}ol{gap:4px}li{flex-direction:column;gap:3px;font-size:13px;position:relative}li:not(:last-child)::after{position:absolute;top:13px;left:calc(50% + 18px);width:calc(100% - 32px)}}
</style>
