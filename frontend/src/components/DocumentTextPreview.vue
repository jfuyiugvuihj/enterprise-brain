<script setup>
import { computed } from 'vue'
import MarkdownIt from 'markdown-it'

const props = defineProps({ text: { type: String, default: '' } })
const markdown = new MarkdownIt({ html: false, linkify: false }).disable(['autolink', 'link', 'image'])

const sections = computed(() => {
  const text = props.text.replaceAll('\r\n', '\n')
  const tableBlocks = /^(?:[\da-f]{32}\.docx · (表\d+(?:（\d+\/\d+段）)?)[^\n]*\n)?(\|[^\n]+\|\n\|(?:[ \t]*:?-+:?[ \t]*\|)+[ \t]*\n(?:\|[^\n]+\|[ \t]*(?:\n|$))+)/gmi
  const result = []
  let end = 0
  for (const table of text.matchAll(tableBlocks)) {
    const prose = text.slice(end, table.index).trim()
    if (prose) result.push({ prose })
    result.push({ title: table[1] || '文档表格', html: markdown.render(table[2]) })
    end = table.index + table[0].length
  }
  const rest = text.slice(end)
  if (rest || !result.length) result.push({ prose: rest })
  return result
})
</script>

<template>
  <div class="text-preview">
    <template v-for="(section, index) in sections" :key="index">
      <p v-if="section.prose">{{ section.prose }}</p>
      <div v-else-if="section.html" class="text-preview__table" role="region" :aria-label="section.title"
        tabindex="0" v-html="section.html" />
    </template>
  </div>
</template>

<style scoped>
.text-preview {
  height: 100%;
  overflow: auto;
  padding: 20px 24px;
  color: var(--legacy-ink-strong);
  background: var(--legacy-paper);
  font-size: 14px;
  line-height: 1.7;
}
.text-preview p { margin: 0 0 16px; white-space: pre-wrap; overflow-wrap: anywhere; }
.text-preview__table { overflow-x: auto; margin-bottom: 16px; }
.text-preview__table :deep(table) { width: 100%; border-collapse: collapse; }
.text-preview__table :deep(th), .text-preview__table :deep(td) {
  padding: 8px 10px;
  min-width: 76px;
  border: 1px solid var(--legacy-line);
  text-align: left;
  vertical-align: top;
  white-space: nowrap;
}
.text-preview__table :deep(th) { background: var(--legacy-fill-mist); }
.text-preview__table :deep(td:last-child) { max-width: 24rem; white-space: normal; overflow-wrap: anywhere; }
@media (max-width: 600px) { .text-preview { padding: 14px 16px; } }
</style>
