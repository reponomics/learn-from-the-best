<script setup lang="ts">
import { computed, ref, watch, nextTick } from 'vue'
import { MAX_QUERY_LENGTH } from '../search-limits'
import { useSuggestions } from '../useSuggestions'
import type { SearchTarget, Suggestion } from '../types'
const props = defineProps<{ modelValue: string; target: SearchTarget; disabled?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [string]; choose: [Suggestion]; submit: [] }>()
const text = computed({ get: () => props.modelValue, set: v => emit('update:modelValue', v) })
const kind = computed(() => props.target)
const { options, error, busy, completed } = useSuggestions(text, kind)
const open = ref(false), active = ref(-1)
const input = ref<HTMLInputElement>()
const list = ref<HTMLUListElement>()
const placeholders: Record<SearchTarget, string> = {
  responses: 'Search response text…', projects: 'Search projects or repositories…', criteria: 'Find a criterion by name or wording…',
  languages: 'Find an implementation language…',
}
const suggestionMessage = computed(() => {
  if (error.value) return error.value
  if (busy.value) return 'Finding matches…'
  if (!completed.value || options.value.length) return ''
  return `No matching ${props.target}. Try another term.`
})
watch(() => props.disabled, disabled => { if (disabled) dismiss() })
watch(options, () => { active.value = -1 })
watch(active, async index => {
  if (index < 0) return
  await nextTick()
  list.value?.children.item(index)?.scrollIntoView?.({ block: 'nearest' })
})
function choose(option: Suggestion) { emit('choose', option); open.value = false; active.value = -1 }
function dismiss() { open.value = false; active.value = -1 }
function moveActive(direction: number) {
  open.value = true
  if (!options.value.length) { active.value = -1; return }
  active.value = Math.max(0, Math.min(active.value + direction, options.value.length - 1))
}
function keydown(event: KeyboardEvent) {
  if (event.key === 'Escape') { dismiss(); return }
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    moveActive(event.key === 'ArrowDown' ? 1 : -1)
    return
  }
  if (event.key !== 'Enter') return
  event.preventDefault()
  const option = open.value ? options.value[active.value] : undefined
  if (option) choose(option); else { dismiss(); emit('submit') }
}
function focus() { input.value?.focus() }
defineExpose({ focus })
</script>
<template>
  <div class="search-shell" data-testid="search-control" @focusout="event => { if (!(event.currentTarget as HTMLElement).contains(event.relatedTarget as Node)) dismiss() }">
    <div class="search-line">
      <input id="search-query" data-testid="response-search" ref="input" v-model="text" :disabled="disabled" type="search" :placeholder="placeholders[target]" :aria-label="placeholders[target].replace('…', '')" role="combobox" aria-autocomplete="list" :aria-expanded="open && options.length > 0" aria-controls="search-options" :aria-activedescendant="active >= 0 && active < options.length && open ? `option-${active}` : undefined" :maxlength="MAX_QUERY_LENGTH" autocomplete="off" @keydown="keydown" @focus="open = true" @input="open = true" class="search-input" />
    </div>
    <ul ref="list" v-if="open && options.length" id="search-options" role="listbox" aria-label="Search suggestions" class="search-options">
      <li v-for="(option, index) in options" :id="`option-${index}`" :key="option.id" role="option" :aria-selected="index === active" @mousedown.prevent @click="choose(option)">
        <strong>{{ option.label }}</strong><span v-if="option.description">{{ option.description }}</span>
      </li>
    </ul>
    <div v-else-if="open && suggestionMessage" class="search-options suggestion-message" role="status">{{ suggestionMessage }}</div>
  </div>
</template>
<style scoped>
.search-shell { position: relative; min-width: 0; }
.search-line { display: flex; min-height: 58px; }
.search-input { flex: 1; width: 100%; min-width: 0; border: 1px solid var(--rr-line-strong); padding: var(--space-3) var(--space-4); font: var(--type-search); background: var(--rr-sunk); caret-color: var(--rr-accent); }
.search-input:disabled { color: var(--rr-muted); opacity: .6; cursor: not-allowed; }
.search-options { position: absolute; z-index: 40; top: 100%; left: 0; right: 0; margin: var(--space-1) 0 0; padding: var(--space-1); list-style: none; background: var(--rr-surface); border: 1px solid var(--rr-line-strong); border-radius: 2px; max-height: min(380px, 50dvh); overflow: auto; overscroll-behavior: contain; }
.search-options li { padding: var(--space-2) var(--space-3); cursor: pointer; }
.search-options li:hover, .search-options li[aria-selected=true] { background: var(--rr-sunk); }
.search-options strong { font: var(--type-label); display: block; overflow-wrap: anywhere; }
.search-options span { font: var(--type-helper); display: block; white-space: normal; overflow-wrap: anywhere; margin-top: var(--space-1); }
.suggestion-message { padding: var(--space-4); }
@media (max-width: 700px) {
  .search-input { padding-inline: var(--space-3); font: var(--type-search-small); }
}
</style>
