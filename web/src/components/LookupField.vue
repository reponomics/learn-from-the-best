<script setup lang="ts">
import { computed, nextTick, ref, useId, watch } from 'vue'
import { MAX_QUERY_LENGTH } from '../search-limits'
import { useSuggestions } from '../useSuggestions'
import type { SearchTarget, Suggestion } from '../types'

const props = defineProps<{ modelValue: string; target: SearchTarget; label: string; id?: string; categories?: string[] }>()
const emit = defineEmits<{ 'update:modelValue': [string]; choose: [Suggestion] }>()
const generatedId = useId()
const inputId = computed(() => props.id || `lookup-${generatedId}`)
const listId = computed(() => `${inputId.value}-options`)
const term = computed({ get: () => props.modelValue, set: value => emit('update:modelValue', value) })
const target = computed(() => props.target)
const { options, error, busy, completed } = useSuggestions(term, target, computed(() => props.categories || []))
const open = ref(false), active = ref(-1)
const input = ref<HTMLInputElement>()
const list = ref<HTMLUListElement>()
const message = computed(() => error.value || (busy.value ? 'Finding matches…' : completed.value && !options.value.length ? 'No matches. Try another term.' : ''))
function dismiss() { open.value = false; active.value = -1 }
function choose(option: Suggestion) { emit('choose', option); dismiss() }
function moveActive(direction: number) {
  open.value = true
  if (!options.value.length) { active.value = -1; return }
  active.value = Math.max(0, Math.min(active.value + direction, options.value.length - 1))
}
function keydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && open.value) { event.preventDefault(); event.stopPropagation(); dismiss(); return }
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    moveActive(event.key === 'ArrowDown' ? 1 : -1)
    return
  }
  if (event.key === 'Enter') {
    event.preventDefault()
    const option = open.value ? options.value[active.value] : undefined
    if (option) choose(option)
  }
}
watch(options, () => { active.value = -1 })
watch(active, async index => {
  if (index < 0) return
  await nextTick()
  list.value?.children.item(index)?.scrollIntoView?.({ block: 'nearest' })
})
defineExpose({ focus: () => input.value?.focus() })
</script>
<template>
  <div class="lookup-field" data-testid="lookup-field" @focusout="event => { if (!(event.currentTarget as HTMLElement).contains(event.relatedTarget as Node)) dismiss() }">
    <input :data-testid="`lookup-${target}`" :id="inputId" ref="input" v-model="term" type="search" :aria-label="label" :placeholder="label" role="combobox" aria-autocomplete="list" :aria-expanded="open && options.length > 0" :aria-controls="listId" :aria-activedescendant="open && active >= 0 && active < options.length ? `${listId}-${active}` : undefined" :maxlength="MAX_QUERY_LENGTH" autocomplete="off" @keydown="keydown" @focus="open = true" @input="open = true" />
    <ul v-if="open && options.length" :id="listId" ref="list" role="listbox" :aria-label="`${label} suggestions`" class="lookup-options">
      <li v-for="(option, index) in options" :id="`${listId}-${index}`" :key="option.id" :data-testid="`lookup-${target}-option-${option.id}`" role="option" :aria-selected="active === index" @mousedown.prevent @click="choose(option)">
        <strong>{{ option.label }}</strong><span v-if="option.description">{{ option.description }}</span>
      </li>
    </ul>
    <p v-else-if="open && message" class="lookup-options lookup-message" role="status">{{ message }}</p>
  </div>
</template>
<style scoped>
.lookup-field { position: relative; min-width: 0; width: 100%; }
input { display: block; width: 100%; min-width: 0; padding: var(--space-1) var(--space-2); font: var(--type-control); background: var(--rr-sunk); }
.lookup-options { position: absolute; z-index: 45; top: calc(100% + var(--space-1)); left: 0; right: 0; max-height: 260px; overflow-y: auto; overscroll-behavior: contain; margin: 0; padding: var(--space-1) 0; list-style: none; background: var(--rr-surface); border: 1px solid var(--rr-line-strong); border-radius: 2px; box-shadow: var(--rr-shadow); }
.lookup-options li { padding: var(--space-2) var(--space-3); cursor: pointer; }
.lookup-options li:hover, .lookup-options li[aria-selected=true] { background: var(--rr-sunk); }
.lookup-options strong { display: block; overflow-wrap: anywhere; font: var(--type-label); }
.lookup-options span { display: block; white-space: normal; overflow-wrap: anywhere; font: var(--type-helper); color: var(--rr-muted); }
.lookup-message { padding: var(--space-3); font: var(--type-helper); }
@media (pointer: coarse) { input { min-height: 44px; } }
</style>
