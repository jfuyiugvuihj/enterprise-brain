<script setup>
defineProps({
  row: { type: Object, required: true },
  status: { type: String, required: true },
  error: { type: String, default: '' },
})
</script>

<template>
  <details class="answer-question">
    <summary>
      <span class="answer-question__copy">
        <strong>{{ row.question }}</strong>
        <span>{{ status }}</span>
      </span>
      <span class="answer-question__open">查看这道题</span>
    </summary>
    <div class="answer-question__detail">
      <template v-if="row.expected_answer">
        <h5>参考答案</h5>
        <p>{{ row.expected_answer }}</p>
      </template>
      <h5>系统给出的回答</h5>
      <p v-if="row.answer" class="answer-question__answer">{{ row.answer }}</p>
      <p v-else>{{ error || '这道题没有可显示的回答。' }}</p>
      <p v-if="row.correct === false">回答没有满足这道题的评分要求，请结合参考答案核对。</p>
      <p v-if="row.requires_evidence && row.evidence_status === 'missing'">这道题要求引用资料，回答中未记录可核对的依据。</p>
      <template v-if="row.evidence?.length">
        <h5>回答引用的资料</h5>
        <ul>
          <li v-for="(reference, index) in row.evidence" :key="index">
            <strong>{{ reference.source_name }}</strong>
            <span> · {{ reference.excerpt }}</span>
          </li>
        </ul>
      </template>
    </div>
  </details>
</template>

<style scoped>
.answer-question { min-width: 0; border: 1px solid var(--border-1); border-radius: 8px; }
.answer-question > summary {
  min-height: 46px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px 12px;
  padding: 10px 12px;
  cursor: pointer;
}
.answer-question__copy { display: grid; gap: 4px; overflow-wrap: anywhere; }
.answer-question__copy span { color: var(--text-2); font-size: 13px; }
.answer-question__open { color: var(--accent); font-size: 13px; }
.answer-question__detail { display: grid; gap: 8px; padding: 12px; border-top: 1px solid var(--border-1); overflow-wrap: anywhere; }
.answer-question__detail :is(h5, p, ul) { margin: 0; }
.answer-question__answer { white-space: pre-wrap; }
</style>
