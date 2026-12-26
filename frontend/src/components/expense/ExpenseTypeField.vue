<script setup>
import { computed } from 'vue'
import { sortSuggestions } from '../../composables/useSearchSuggestions'
import UiSearchSuggestions from '../ui/UiSearchSuggestions.vue'

defineProps({ disabled: Boolean, inputTestid: String })
const type = defineModel({ type: String, default: '' })
const names = ['住宿费', '交通费', '市内交通费', '差旅费', '餐费', '办公费', '通讯费', '培训费', '业务招待费']
const choices = computed(() => sortSuggestions(names.filter(name => name.includes(type.value.trim()))
  .map(name => ({ label: name, category: '常用' })), type.value))
</script>

<template>
  <label>费用类型
    <UiSearchSuggestions v-model="type" label="费用类型" :maxlength="80" required
      placeholder="如住宿费、交通费" :disabled="disabled" :input-testid="inputTestid"
      :items="choices" empty-hint="可直接使用填写的费用类型。"
      @select="type = $event.label" />
  </label>
</template>
