<script setup>
import { computed } from 'vue'
import { classificationLabel, sourceDepartment, formatMoment } from '../lib/provenance.js'

const props = defineProps({
  headline: { type: Object, required: true },
  // 屏上此刻有没有正文：卡片不许替正文说话，所以只读它有没有。
  hasAnswer: { type: Boolean, default: false },
  hasSourceList: { type: Boolean, default: false },
  answerFailed: { type: Boolean, default: false },
  // 这一轮还在流吗（面板的 loading 落在最后一条回答上）。
  streaming: { type: Boolean, default: false },
})

const rows = computed(() => (Array.isArray(props.headline?.rows) ? props.headline.rows : []))

const hitCount = computed(() => Number(props.headline?.hitCount) || 0)
const hiddenCount = computed(() => Number(props.headline?.hiddenCount) || 0)
// 「画了几条」与「命中几条」的差：截断要说成截断，不许说成全部。
const moreCount = computed(() => Math.max(0, hitCount.value - rows.value.length))

const face = computed(() => {
  const named = `${rows.value.length ? rows.value.length : hitCount.value} 处资料`
  if (props.answerFailed) {
    return {
      kind: 'failed',
      tone: 'warn',
      headline: `找到了 ${named}，未能生成回答`,
      detail: '本轮处理失败，请稍后重试或直接查看原文。',
    }
  }
  if (props.hasAnswer) {
    return {
      kind: 'filled',
      tone: 'muted',
      headline: `查找时参考了 ${named}`,
      detail: '完整回答见下方，引用前请核对原文。',
    }
  }
  if (props.streaming) {
    return {
      kind: 'pending',
      tone: 'info',
      headline: `已找到 ${named}`,
      detail: '正在根据资料整理回答，请稍候。',
    }
  }
  return {
    kind: 'unfilled',
    tone: 'warn',
    headline: '找到相关资料，但未能生成回答',
    detail: '请重新提问。如多次遇到这个问题，请联系管理员。',
  }
})
</script>

<template>
  <section
    v-if="!hasSourceList || (!hasAnswer && !answerFailed)"
    class="headline-card"
    :class="`headline-card--${face.tone}`"
    role="status"
    data-testid="r48-headline-card"
    :data-kind="face.kind"
  >
    <p class="headline-title" data-testid="r48-headline-title">{{ face.headline }}</p>
    <ul v-if="rows.length" class="headline-rows" data-testid="r48-headline-rows">
      <li v-for="row in rows" :key="row.sourceId || row.filename" class="headline-row">
        <span class="headline-file">{{ row.filename }}</span>
        <span v-if="classificationLabel(row.classification)" class="headline-tag">{{ classificationLabel(row.classification) }}</span>
        <span v-if="sourceDepartment(row)" class="headline-tag">{{ sourceDepartment(row) }}</span>
        <span v-if="row.versionId" class="headline-tag">版本 {{ row.versionId }}</span>
        <span v-if="formatMoment(row.effectiveDate)" class="headline-tag">知识库更新 {{ formatMoment(row.effectiveDate) }}</span>
      </li>
    </ul>
    <p v-if="moreCount" class="headline-more" data-testid="r48-headline-more">另有 {{ moreCount }} 处资料未列出。</p>
    <p v-if="hiddenCount" class="headline-more" data-testid="r48-headline-hidden">另有 {{ hiddenCount }} 处资料需要查看权限。</p>
    <p class="headline-detail" data-testid="r48-headline-detail">
      {{ face.detail }}
    </p>
  </section>
</template>

<style scoped>
.headline-card {
  margin: 0 0 var(--s-2);
  padding: var(--s-2);
  border: 1px solid var(--border-1);
  border-left: 2px solid var(--border-2);
  border-radius: var(--r-sm);
  background: var(--surface-1);
  font-size: var(--t-xs);
  color: var(--text-2);
}

.headline-title {
  margin: 0;
  font-size: var(--t-sm);
  color: var(--text-1);
}

.headline-rows {
  margin: var(--s-1) 0 0;
  padding-left: var(--s-3);
  display: grid;
  gap: var(--s-1);
}

.headline-row {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--s-1);
}

.headline-file {
  color: var(--text-1);
}

.headline-tag {
  padding: 0 var(--s-1);
  border: 1px solid var(--border-1);
  border-radius: var(--r-sm);
  font-size: var(--t-xs);
  color: var(--text-3);
}

.headline-more {
  margin: var(--s-1) 0 0;
  color: var(--text-3);
}

.headline-detail {
  margin: var(--s-1) 0 0;
  color: var(--text-3);
}

.headline-age {
  color: var(--text-3);
}

.headline-card--info {
  border-left-color: var(--accent);
}

.headline-card--warn {
  border-left-color: var(--warning);
}

.headline-card--warn .headline-title {
  color: var(--warning);
}
</style>
