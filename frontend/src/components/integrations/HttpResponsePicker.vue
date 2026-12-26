<script setup>
import { ref, watch } from 'vue'
import { types, label } from './httpTemplates'
const props = defineProps({ modelValue: Array, binding: String })
const emit = defineEmits(['update:modelValue'])
const sample = ref(''), fields = ref([]), error = ref(''), selected = ref('')
const manual = ref(''), alias = ref(''), kind = ref('string')
function clear() { sample.value = ''; fields.value = []; error.value = ''; selected.value = ''; manual.value = ''; alias.value = '' }
watch(() => props.binding, clear)
function parse() {
  fields.value = []; error.value = ''; selected.value = ''
  try {
    if (sample.value.length > 262144) throw new Error()
    const root = JSON.parse(sample.value)
    if (!root || typeof root !== 'object') throw new Error()
    const rows = []
    function walk(value, path, depth) {
      if (depth > 12 || rows.length >= 500) return
      if (Array.isArray(value)) { if (value.length) walk(value[0], path + '[]', depth + 1); return }
      if (value && typeof value === 'object') {
        for (const [key, child] of Object.entries(value)) {
          if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key) || rows.length >= 500) continue
          const next = path + '.' + key
          if (child && typeof child === 'object') {
            rows.push({ path: next, depth, branch: true }); walk(child, next, depth + 1)
          } else {
            const type = typeof child === 'boolean' ? 'boolean' : typeof child === 'number' ? (Number.isInteger(child) ? 'integer' : 'number') : 'string'
            rows.push({ path: next, depth, type })
          }
        }
      }
    }
    walk(root, 'body', 0); fields.value = rows
    if (!rows.some(r => !r.branch)) error.value = '样例中没有可选字段，请手填字段路径。'
  } catch { error.value = '无法解析 JSON，请检查样例格式或手填字段路径。' }
}
function pick(row) {
  selected.value = row.path; manual.value = row.path; kind.value = row.type
  alias.value = row.path.split('.').at(-1).replace(/\[\]/g, '')
}
function add() {
  error.value = ''
  if (!/^body\.[A-Za-z_]\w*(?:\[\])?(?:\.(?:[A-Za-z_]\w*|\d+)(?:\[\])?)*$/.test(manual.value) || !/^[A-Za-z][A-Za-z0-9_]{0,39}$/.test(alias.value)) {
    error.value = '请填写以 body. 开头的字段路径和唯一英文标识。'; return
  }
  if (props.modelValue.some(r => r.as === alias.value || r.from === manual.value)) { error.value = '该路径或英文标识已存在，请选择其他字段。'; return }
  emit('update:modelValue', [...props.modelValue, { from: manual.value, as: alias.value, type: kind.value }])
  selected.value = ''; manual.value = ''; alias.value = ''
}
function patch(i, key, value) { emit('update:modelValue', props.modelValue.map((r, n) => n === i ? { ...r, [key]: value } : r)) }
function remove(i) { emit('update:modelValue', props.modelValue.filter((_, n) => n !== i)) }
</script>
<template>
  <section class="picker">
    <h4>只读取以下字段</h4>
    <p>粘贴脱敏 JSON 样例，在本机选择字段。样例不会上传或保存。数组使用第一项展示结构。</p>
    <label>响应样例<textarea v-model="sample" rows="4" placeholder='{"data":{"id":"SO-1042"}}'></textarea></label>
    <div><button type="button" @click="parse">查看字段树</button> <button type="button" @click="clear">清空样例</button></div>
    <div v-if="fields.length" class="tree" aria-label="响应字段树">
      <template v-for="row in fields" :key="row.path">
        <div v-if="row.branch" :style="{paddingLeft: row.depth * 14 + 'px'}">▾ {{ row.path }}</div>
        <button v-else type="button" :style="{marginLeft: row.depth * 14 + 'px'}" :aria-pressed="selected === row.path" @click="pick(row)">{{ row.path }} · {{ types[row.type] }}</button>
      </template>
    </div>
    <details :open="!!selected"><summary>选择字段或手动填写</summary>
      <div class="grid">
        <label>对方返回<input v-model="manual" placeholder="body.data.id"></label>
        <label>本地字段名<input v-model="alias" placeholder="id"></label>
        <label>类型<select v-model="kind"><option v-for="(v,k) in types" :key="k" :value="k">{{ v }}</option></select></label>
      </div>
      <button type="button" @click="add">添加返回字段</button>
    </details>
    <p v-if="error" role="alert">{{ error }}</p>
    <div v-for="(r,i) in modelValue" :key="i" class="grid">
      <label>对方返回<input :value="r.from" @input="patch(i,'from',$event.target.value)"></label>
      <label>本地字段名<input :value="r.as" @input="patch(i,'as',$event.target.value)"></label>
      <label>类型<select :value="r.type" @change="patch(i,'type',$event.target.value)"><option v-for="(v,k) in types" :key="k" :value="k">{{ v }}</option></select></label>
      <label>中文别名<input :value="r.label || ''" :placeholder="label(r.as)" @input="patch(i,'label',$event.target.value)"></label>
      <label>业务编码<input :value="r.code || ''" maxlength="48" @input="patch(i,'code',$event.target.value)"></label>
      <label>币种<input :value="r.currency || ''" maxlength="8" placeholder="例如 CNY" @input="patch(i,'currency',$event.target.value)"></label>
      <label>单位<input :value="r.unit || ''" placeholder="件、元" @input="patch(i,'unit',$event.target.value)"></label>
      <label>可见级别<select :value="r.level || 1" @change="patch(i,'level',Number($event.target.value))"><option v-for="n in 3" :key="n" :value="n">{{ n }} 级</option></select></label>
      <button type="button" @click="remove(i)">移除返回字段</button>
    </div>
  </section>
</template>
<style scoped>
.tree { display: grid; justify-items: start; gap: 4px; max-height: 240px; overflow: auto; padding: 8px 0; }
.tree button[aria-pressed="true"] { outline: 2px solid #409eff; }
textarea { width: 100%; box-sizing: border-box; }
</style>
