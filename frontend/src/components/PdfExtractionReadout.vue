<script setup>
defineProps({
  lines: { type: Array, required: true },
  label: { type: String, default: '' },
  variant: { type: String, default: 'upload' },
})
</script>

<template>
  <div :class="variant === 'preview' ? 'up-pdf up-pdf-preview' : 'up-pdf'" role="status">
    <strong v-if="label">{{ label }}</strong>
    <p
      v-for="line in lines"
      :key="line.key"
      class="up-pdf-line"
      :data-pdf-line="line.key"
      :data-pdf-tone="line.tone"
    >
      <span v-if="line.tone === 'warn'" class="up-pdf-mark" aria-hidden="true">⚠</span>
      <span class="up-pdf-text">{{ line.lead }}</span>
      <span
        v-for="(entry, index) in line.entries"
        :key="entry.word"
        class="up-pdf-bucket"
        :data-pdf-source="entry.word"
      >{{ index ? ' · ' : '：' }}{{ entry.text }}</span>
    </p>
  </div>
</template>

<style scoped>
.up-pdf {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-top: 4px;
  padding-top: 4px;
  border-top: 1px solid var(--legacy-line-pale);
  color: var(--legacy-ink-soft);
  font-size: 10px;
  line-height: 1.45;
}

.up-pdf-preview {
  flex-shrink: 0;
  margin-top: 0;
  padding: 6px 16px;
  border-top: none;
  border-bottom: 1px solid var(--legacy-line-pale);
  font-size: 12px;
}

.up-pdf-line { display: flex; flex-wrap: wrap; margin: 0; }
.up-pdf-line[data-pdf-tone="warn"] { color: var(--legacy-ep-danger); }
.up-pdf-mark { margin-right: 4px; }
</style>
