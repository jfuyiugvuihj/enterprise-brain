<script setup>
import {inject} from 'vue'
const departmentName=inject('integrationDepartmentName',key=>key)
import {ref,watch,nextTick} from 'vue'
const props=defineProps({departments:Array,department:String})
const heading=ref()
function showImport(){missing.value='mapping';expanded.value=true;nextTick(()=>{heading.value?.focus();heading.value?.scrollIntoView({block:'center'})})}
defineExpose({showImport})
const emit=defineEmits(['ask'])
const dept=ref(props.department||(props.departments.length===1?props.departments[0]:''))
watch(()=>props.department,value=>{dept.value=value||(props.departments.length===1?props.departments[0]:'')})
const missing=ref('connection'),expanded=ref(false)
</script>
<template>
  <button v-if="!expanded" @click="expanded=true">请管理员协助</button>
  <article v-else>
    <h3 ref="heading" tabindex="-1">请同部门的接口管理员协助</h3>
    <p>保存当前步骤，仅共享业务名称、查询和写入项数、部门及所选需求。导入说明的缺项仅共享序号。申请后需重新预演。不要提供密码。你可以在接入首页查看处理进度。</p>
    <label>办理部门<select v-model="dept" :disabled="!!department"><option value="">请选择部门</option><option v-for="d in departments" :key="d" :value="d">{{departmentName(d)}}</option></select></label>
    <label>需要什么帮助<select v-model="missing"><option value="connection">连接软件并开通访问</option><option value="account">更新登录信息</option><option value="mapping">核对商品和字段</option></select></label>
    <p v-if="!departments.length" role="alert">账号尚未分配可用部门，请让组织管理员在账号与组织中分配部门后重新登录。</p>
    <button :disabled="!dept" class="primary" @click="emit('ask',{department:dept,missing})">保存并申请协助</button>
    <button @click="expanded=false">取消</button>
  </article>
</template>
