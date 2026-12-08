<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElInput, type InputInstance } from 'element-plus'
import LookupField from './LookupField.vue'
import { MAX_QUERY_LENGTH } from '../search-limits'
import type { SearchTarget, Suggestion } from '../types'
const props = defineProps<{ modelValue: string; target: SearchTarget; disabled?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [string]; choose: [Suggestion]; submit: [] }>()
const text = computed({ get: () => props.modelValue, set: value => emit('update:modelValue', value) })
const input = ref<InputInstance>()
const lookup = ref<{ focus: () => void }>()
const placeholders: Record<SearchTarget, string> = {
  responses: 'Search response text…', projects: 'Search projects or repositories…', criteria: 'Find a criterion by name or wording…',
  languages: 'Find an implementation language…',
}
defineExpose({ focus: () => props.target === 'responses' ? input.value?.focus() : lookup.value?.focus() })
</script>
<template>
  <div class="search-shell" data-testid="search-control">
    <ElInput v-if="target === 'responses'" id="search-query" data-testid="response-search" ref="input" v-model="text" :disabled="disabled" type="search" :placeholder="placeholders[target]" :aria-label="placeholders[target].replace('…', '')" :maxlength="MAX_QUERY_LENGTH" autocomplete="off" @keydown.enter.prevent="emit('submit')">
      <template #prefix><svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.5" stroke="currentColor" stroke-width="1.5" /><path d="m13 13 4 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" /></svg></template>
    </ElInput>
    <LookupField v-else ref="lookup" id="search-query" input-test-id="response-search" submit-on-enter v-model="text" :target="target" :disabled="disabled" :placeholder="placeholders[target]" :label="placeholders[target].replace('…', '')" :empty-message="`No matching ${target}. Try another term.`" @choose="emit('choose', $event)" @submit="emit('submit')" />
  </div>
</template>
<style scoped>
.search-shell { min-width: 0; }
.search-shell :deep(.el-input__wrapper) { min-height: 44px; padding-inline: var(--space-4); border-radius: var(--card-radius); }
.search-shell :deep(.el-input__inner) { font: var(--type-search); }
.search-shell svg { width: 20px; height: 20px; }
@media (max-width: 700px) {
  .search-shell :deep(.el-input__wrapper) { padding-inline: var(--space-3); }
  .search-shell :deep(.el-input__inner) { font: var(--type-search-small); }
}
</style>
