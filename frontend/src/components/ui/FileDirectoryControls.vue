<script setup>
import { nextTick, ref } from 'vue'
defineProps({ pages: Number, label: String, active: Boolean })
const page = defineModel('page', { required: true })
const order = defineModel('order', { required: true })
defineEmits(['reset'])
const pager = ref(null)
async function move(delta) {
  page.value += delta
  await nextTick()
  pager.value?.scrollIntoView({ block: 'start' })
}
</script>

<template>
  <nav class="file-controls" :aria-label="label + '排序与翻页'">
    <select v-model="order" :aria-label="label + '排列顺序'">
      <option value="">默认顺序</option>
      <option value="latest">最新在前</option>
      <option value="oldest">最早在前</option>
      <option value="name">按名称排序</option>
    </select>
    <div v-if="pages > 1" ref="pager" class="pager">
      <button type="button" :disabled="page <= 1" @click="move(-1)">上一页</button>
      <span role="status">{{ page }} / {{ pages }}</span>
      <button type="button" :disabled="page >= pages" @click="move(1)">下一页</button>
    </div>
    <button v-if="active || order || page > 1" type="button" class="reset" @click="$emit('reset')">重置筛选</button>
  </nav>
</template>

<style scoped>
.file-controls, .pager { display:flex; flex-wrap:wrap; gap:8px; align-items:center; color:var(--ink-soft); font-size:14px }
.pager { scroll-margin-top: 175px }
.file-controls { margin:8px 0 12px }
button, select { border:1px solid var(--line-strong); background:var(--surface-1); color:var(--ink); border-radius:9px; font:inherit; min-height:40px; padding:4px 9px; cursor:pointer }
button:disabled { opacity:.5; cursor:default }
.reset { color:var(--accent); border-color:transparent }
@media(max-width:600px) {
  button, select { min-height:44px }
  .pager { order:2; flex:1 0 100%; justify-content:space-between }
}
</style>
