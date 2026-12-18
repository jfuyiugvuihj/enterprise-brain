<script setup>
import { computed, nextTick, onBeforeUnmount, ref, useId, watch } from 'vue'
import { moveActiveIndex } from './list-nav.js'

const props = defineProps({
  label: { type: String, required: true },
  placeholder: { type: String, default: '' },
  items: { type: Array, default: () => [] },
  limit: { type: Number, default: 5 },
  status: { type: String, default: '' },
  maxlength: Number,
  disabled: Boolean,
  required: Boolean,
  showWhenEmpty: Boolean,
  inputTestid: String,
  moreAvailable: Boolean,
  emptyHint: { type: String, default: '没有匹配的建议，请换个关键词。' },
})
const model = defineModel({ type: String, default: '' })
const emit = defineEmits(['open', 'select', 'submit', 'toggle'])
const uid = useId()
const field = ref(null)
defineExpose({
  focus: () => field.value?.focus(), select: () => field.value?.select(), close,
  show: () => { field.value?.focus(); opened.value = true },
})
const opened = ref(false)
const composing = ref(false)
const active = ref(-1)
const expanded = ref(false)
const options = computed(() => expanded.value || (!props.moreAvailable && props.items.length <= props.limit)
  ? props.items
  : [...props.items.slice(0, props.limit), { more: true, label: props.moreAvailable ? '查看全部结果' : '查看全部建议' }])
const showing = computed(() => opened.value && !composing.value && (props.showWhenEmpty || model.value.trim()))
const visible = computed(() => !!(showing.value && options.value.length))
const list = ref(null)
// Collapsing an inline list on pointer-down moves the button under the pointer
// before the browser dispatches click. Keyboard focus changes close immediately.
let pressed = false
let closeTimer
function press() { pressed = true }
function release() {
  pressed = false
  clearTimeout(closeTimer)
  closeTimer = setTimeout(() => {
    if (document.activeElement !== field.value) close()
  }, 0)
}
function stopTracking() {
  if (typeof document === 'undefined') return
  document.removeEventListener('pointerdown', press, true)
  document.removeEventListener('pointerup', release, true)
  document.removeEventListener('pointercancel', release, true)
  pressed = false
  clearTimeout(closeTimer)
}
watch(opened, value => {
  stopTracking()
  if (!value || typeof document === 'undefined') return
  document.addEventListener('pointerdown', press, true)
  document.addEventListener('pointerup', release, true)
  document.addEventListener('pointercancel', release, true)
})
onBeforeUnmount(stopTracking)

watch(() => opened.value && !composing.value, value => emit('toggle', value))
watch([model, () => props.items], () => {
  active.value = -1
  expanded.value = false
})
function close() {
  active.value = -1
  opened.value = false
  expanded.value = false
}
function pick(item) {
  if (item.more) {
    if (props.moreAvailable) {
      close()
      emit('submit')
      return
    }
    expanded.value = true
    active.value = props.limit
    showActive()
    return
  }
  close()
  emit('select', item)
}
async function showActive() {
  await nextTick()
  list.value?.children[active.value]?.scrollIntoView({ block: 'nearest' })
}
function handleKey(event) {
  if (event.isComposing || composing.value || event.keyCode === 229) return
  if (event.key === 'Escape') {
    if (model.value) event.preventDefault()
    if (visible.value) event.stopPropagation()
    close()
  } else if (event.key === 'Enter') {
    event.preventDefault()
    if (visible.value && options.value[active.value]) return pick(options.value[active.value])
    close()
    emit('submit')
  } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    opened.value = true
    if (!visible.value) return
    event.preventDefault()
    active.value = moveActiveIndex(active.value, options.value.length, event.key, { orientation: 'vertical' })
    showActive()
  }
}
</script>

<template>
  <div class="search-suggestions">
    <div class="search-suggestions-field"
      @mousedown="$event.target.closest('button') && $event.preventDefault()"
      @click.capture="$event.target.closest('button') && close()">
      <input
        ref="field" v-model="model" type="search" role="combobox" autocomplete="off" enterkeyhint="search"
        :maxlength="maxlength" :disabled="disabled" :required="required" :data-testid="inputTestid"
        :aria-label="label" :placeholder="placeholder" aria-autocomplete="list"
        :aria-expanded="visible" :aria-controls="visible ? uid : undefined"
        :aria-activedescendant="visible && active >= 0 ? uid + '-' + active : undefined"
        @focus="emit('open')" @input="opened = true" @click="opened = true"
        @blur="!pressed && close()" @keydown="handleKey"
        @compositionstart="composing = true" @compositionend="composing = false"
      />
      <slot />
    </div>
    <p v-if="showing && (status || !options.length)" role="status">{{ status || emptyHint }}</p>
    <ul v-if="visible" :id="uid" ref="list" role="listbox" aria-label="搜索建议">
      <li
        v-for="(item, index) in options" :id="uid + '-' + index" :key="index"
        role="option" :aria-selected="active === index" @mousedown.prevent @click.prevent="pick(item)"
      >
        <span v-if="item.category">{{ item.category }}</span>
        <div>{{ item.label }}<small v-if="item.detail">{{ item.detail }}</small></div>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.search-suggestions-field { display: flex; gap: 8px; }
.search-suggestions { min-width: 0; width: 100%; }
.search-suggestions-field input {
  flex: 1; width: 100%; min-height: 44px; min-width: 0; font-size: 16px; scroll-margin: 5rem 0 14rem;
  border: 1px solid var(--line-strong); border-radius: 10px; padding: 7px 12px;
  background: var(--surface-1); color: var(--ink); box-sizing: border-box;
}
.search-suggestions-field input:focus { outline: 2px solid var(--accent); outline-offset: 1px; }
.search-suggestions p { margin: 6px 0; font-size: 13px; color: var(--ink-soft); }
.search-suggestions ul {
  padding: 4px; margin: 6px 0 0; list-style: none; border: 1px solid var(--line);
  border-radius: 12px; max-height: min(42dvh, 300px); overflow: auto; background: var(--surface-1);
}
.search-suggestions li {
  display: flex; align-items: center; gap: 10px; padding: 7px 10px; min-height: 44px;
  font-size: 14px; border-radius: 8px; cursor: pointer; overflow-wrap: anywhere;
  scroll-margin-block-end: 84px;
}
.search-suggestions li:hover, .search-suggestions li[aria-selected="true"] { background: var(--surface-3); }
.search-suggestions li span { flex: none; color: var(--accent); font-size: 13px; max-width: 6em; }
.search-suggestions li div { min-width: 0; color: var(--ink); line-height: 1.45; }
.search-suggestions li small { display: block; font-size: 13px; color: var(--ink-soft); }
</style>
