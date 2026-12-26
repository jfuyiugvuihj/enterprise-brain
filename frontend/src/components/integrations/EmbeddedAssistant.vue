<script setup>
import {onBeforeUnmount,onMounted,ref} from 'vue'
import {BookOpen,Send} from 'lucide-vue-next'
import {UiButton} from '../ui'
import {http,getToken,clearSession} from '../../lib/http'
import './integration.css'

const props=defineProps({publicationId:String})
const route='/assistants/'+props.publicationId
const assistant=ref(null)
const token=ref('')
const message=ref('')
const result=ref(null)
const question=ref('')
const sent=ref('')
const busy=ref(false)
const origin=location.origin
const standalone=window.self===window.top
let epoch=0
let session=''
function reset(){
  epoch++;assistant.value=null;result.value=null;question.value='';sent.value=''
  token.value='';busy.value=false;session='';message.value=''
}
function check(){
  if(getToken()!==session){reset();load()}
}
function fail(e){
  if(e.response?.status===401||e.response?.status===403)reset()
  const detail=e.response?.data?.detail
  message.value=typeof detail==='string'?detail:detail?.code==='model_cold_start'?detail.message:'本次请求未取得结果，请检查内网连接。'
}
async function load(){
  if(!getToken()){message.value='请在当前浏览器登录企业智脑后再打开助手。';return}
  const run=++epoch
  session=getToken()
  busy.value=true;message.value=''
  try{
    const {data}=await http.get(route)
    if(run===epoch)assistant.value=data
  }catch(e){if(run===epoch)fail(e)}
  finally{if(run===epoch)busy.value=false}
}
async function ask(){
  if(!question.value.trim()||busy.value)return
  const run=epoch
  sent.value=question.value.trim()
  busy.value=true;message.value='';result.value=null;token.value=''
  try{
    const {data}=await http.post(route+'/ask',{question:sent.value},{timeout:180000})
    if(run===epoch){result.value=data;question.value=''}
  }catch(e){if(run===epoch)fail(e)}
  finally{if(run===epoch)busy.value=false}
}
async function credential(remove){
  if(!confirm(remove?'确认撤销此助手的个人凭证？':'生成新凭证后原凭证立即失效，继续吗？'))return
  const run=epoch
  busy.value=true;message.value='';token.value=''
  try{
    const {data}=await http[remove?'delete':'post'](route+'/credential')
    if(run===epoch){token.value=data.token||'';if(remove)message.value='个人凭证已撤销。'}
  }catch(e){if(run===epoch)fail(e)}
  finally{if(run===epoch)busy.value=false}
}
async function source(d){
  const run=epoch
  try{
    const {data}=await http.get(route+'/source',
      {params:{filename:d.filename,version:d.version},responseType:'blob'})
    if(epoch!==run||session!==getToken())return
    // Force a download; never run any document as same-origin web content.
    const link=document.createElement('a')
    link.href=URL.createObjectURL(new Blob([data],{type:'application/octet-stream'}))
    link.download=d.filename
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),30000)
  }catch(e){
    if(epoch!==run)return
    if([401,403].includes(e.response?.status))reset()
    message.value='下载失败，请检查当前账号和助手授权。'
  }
}
function signout(){clearSession();reset();load()}
onMounted(()=>{load();window.addEventListener('storage',check);window.addEventListener('pageshow',check)})
onBeforeUnmount(()=>{reset();window.removeEventListener('storage',check);window.removeEventListener('pageshow',check)})
</script>
<template>
  <main class="work embedded">
    <section class="box">
      <div class="bar"><h2><BookOpen :size="17"/> {{assistant?.title||'知识助手'}}</h2>
        <UiButton v-if="assistant" @click="signout">退出登录</UiButton></div>
      <p v-if="message" role="status">{{message}}</p>
      <div v-if="!assistant" class="bar"><a href="/" target="_blank" rel="noopener">登录企业智脑 ↗</a>
        <UiButton :disabled="busy" @click="load">{{busy?'核对授权中…':'重新检查'}}</UiButton></div>
      <template v-else>
        <p>每次独立提问，仅依据获准资料回答。</p>
        <div v-if="sent" class="question">{{sent}}</div>
        <div v-if="result" class="reply">{{result.answer}}</div>
        <p v-if="result?.citations?.length"><strong>参考资料</strong></p>
        <button v-for="c in result?.citations" :key="c.filename" class="source" @click="source(c)">下载《{{c.filename}}》 · 第 {{c.version}} 版</button>
        <small v-if="result">请求号 {{result.request_id}}</small>
        <p v-if="busy&&sent&&!result" role="status">正在查阅授权资料。首次使用可能需要加载本地模型，请稍候。</p>
        <form @submit.prevent="ask">
          <textarea v-model="question" aria-label="输入问题" placeholder="想了解哪条制度？" maxlength="1500" rows="3" :disabled="busy"/>
          <div class="bar">
            <UiButton :disabled="busy" @click="sent='';result=null;question='';message=''">清空</UiButton>
            <UiButton variant="primary" type="submit" :disabled="busy||!question.trim()"><Send :size="15"/> {{busy?'正在处理…':'发送'}}</UiButton>
          </div>
        </form>
        <details v-if="standalone" @toggle="token=''">
          <summary>连接个人 AI 客户端</summary>
          <p>仅在受信任的内网客户端使用。个人凭证有效 8 小时，请勿分享。</p>
          <code>服务地址 {{origin}}/v1<br>模型 {{publicationId}}</code>
          <div class="bar"><UiButton :disabled="busy" @click="credential(false)">生成个人凭证</UiButton>
            <UiButton :disabled="busy" @click="credential(true)">撤销凭证</UiButton></div>
          <code v-if="token">{{token}}</code>
        </details>
      </template>
    </section>
  </main>
</template>
<style scoped>
.embedded{max-width:800px;margin:auto;padding:clamp(10px,3vw,24px);height:100dvh;box-sizing:border-box;overflow:auto}
.embedded form{margin-top:24px}
.embedded textarea{width:100%;resize:vertical}
.question,.reply{padding:14px 16px;border-radius:12px;white-space:pre-wrap;margin:14px 0}
.question{margin-left:12%;background:var(--bg-panel-2)}
.reply{background:var(--bg)}
.source{display:block;background:none;color:var(--cyan);font:inherit;text-align:left;cursor:pointer;border:0;padding:6px 0;overflow-wrap:anywhere}
.embedded small{display:block}
</style>
