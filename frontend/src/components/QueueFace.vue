<script setup>
// 这里只发出用户意图，取消由问答页处理，批准和驳回在待办页完成。
import UiButton from './ui/UiButton.vue'
defineProps({
  face: {
    type: Object,
    required: true,
  },
  stats: {
    type: Object,
    default: null,
  },
})

const emit = defineEmits(['retry', 'action', 'cancel'])
</script>

<template>
  <p
    class="queue-face"
    :class="`queue-face--${face.tone}`"
    data-testid="queue-face"
    :data-kind="face.kind"
    :data-ahead="face.ahead === null ? 'unknown' : face.ahead"
    role="status"
    aria-live="polite"
  >
    <span class="queue-headline" data-testid="queue-headline">{{ face.headline }}</span>
    <span v-if="face.detail" class="queue-detail" data-testid="queue-detail">{{ face.detail }}</span>
    <span v-if="stats && face.kind === 'queued'" class="queue-stats" data-testid="queue-stats">{{ stats.headline }}</span>
    <UiButton
      v-if="face.retryable"
      class="queue-retry"
      size="sm"
      data-testid="queue-retry"
      @click="emit('retry')"
    >按原文再问一次</UiButton>
    <UiButton
      v-if="face.action"
      class="queue-retry"
      variant="primary"
      data-testid="queue-action"
      :data-action="face.action.kind"
      @click="emit('action', face.action)"
    >{{ face.action.label }}</UiButton>
    <UiButton
      v-if="face.cancellable"
      class="queue-retry"
      variant="danger"
      size="sm"
      :loading="Boolean(face.cancelling)"
      data-testid="queue-cancel"
      @click="emit('cancel')"
    >{{ face.cancelRetry ? '重试取消' : (face.cancelling ? '取消中…' : '取消任务') }}</UiButton>
  </p>
</template>

<style scoped>
.queue-face {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  overflow-wrap: anywhere;
  gap: var(--s-1) var(--s-2);
  margin: 0 0 var(--s-1);
  padding: var(--s-3) var(--s-4);
  border: 1px solid color-mix(in srgb, var(--accent) 40%, var(--border-1));
  border-radius: var(--r-md);
  background: var(--surface-1);
  font-size: var(--t-sm);
  line-height: 1.6;
  color: var(--text-2);
}

.queue-headline {
  font-weight: 600;
  color: var(--text-1);
}

.queue-stats {
  color: var(--text-3);
}

.queue-face--danger {
  border-color: color-mix(in srgb, var(--danger) 45%, var(--border-1));
}

.queue-face--danger .queue-headline {
  color: var(--danger);
}

.queue-face--warn {
  border-color: color-mix(in srgb, var(--warning) 45%, var(--border-1));
}

.queue-retry {
  min-height: 44px;
  margin-top: var(--s-1);
}

.queue-retry:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
</style>