<script setup>
defineProps({ offset: Number, size: Number, next: Number, busy: Boolean, oldest: Boolean, label: String })
defineEmits(['move', 'sort'])
</script>
<template>
  <nav class="history-pages" :aria-label="label">
    <button type="button" :disabled="busy" @click="$emit('sort', !oldest)">{{ oldest ? '最早在前 ↑' : '最新在前 ↓' }}</button>
    <template v-if="offset || next != null">
      <button type="button" :disabled="busy || !offset" @click="$emit('move', Math.max(0, offset - size))">上一页</button>
      <span role="status">第 {{ Math.floor(offset / size) + 1 }} 页</span>
      <button type="button" :disabled="busy || next == null" @click="$emit('move', next)">下一页</button>
    </template>
  </nav>
</template>
<style scoped>
.history-pages { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 8px 0; font-size: 14px; }
.history-pages button { color: var(--ink); border: 1px solid var(--line-strong); border-radius: 9px; background: var(--surface-1); min-height: 44px; padding: 6px 9px; font: inherit; cursor: pointer; }
.history-pages button:disabled { opacity: .5; cursor: default; }
@media (max-width: 520px) { .history-pages { font-size: 13px; gap: 4px; } .history-pages button { padding: 5px; } }
</style>
