<script setup lang="ts">
import { nextTick, ref } from 'vue'

const props = defineProps<{ modelValue: 'responses' | 'findings' }>()
const emit = defineEmits<{ 'update:modelValue': ['responses' | 'findings'] }>()
const tabs = [{ id: 'responses', label: 'Responses' }, { id: 'findings', label: 'Findings' }] as const
const root = ref<HTMLElement>()
async function move(event: KeyboardEvent) {
  const current = tabs.findIndex(tab => tab.id === props.modelValue)
  const moves: Record<string, number> = { ArrowLeft: 1 - current, ArrowRight: 1 - current, Home: 0, End: 1 }
  const index = moves[event.key]
  if (index === undefined) return
  event.preventDefault()
  emit('update:modelValue', tabs[index].id)
  await nextTick()
  root.value?.querySelectorAll<HTMLButtonElement>('[role="tab"]')[index]?.focus()
}
</script>

<template>
  <div ref="root" data-testid="workspace-tabs" role="tablist" aria-label="Workspace views" class="workspace-tabs" @keydown="move">
    <button v-for="tab in tabs" :id="`view-${tab.id}`" :data-testid="`view-${tab.id}`" :key="tab.id" type="button" role="tab"
      :aria-controls="`panel-${tab.id}`" :aria-selected="modelValue === tab.id"
      :tabindex="modelValue === tab.id ? 0 : -1" @click="emit('update:modelValue', tab.id)">{{ tab.label }}</button>
  </div>
</template>

<style scoped>
.workspace-tabs { display: flex; align-items: stretch; gap: var(--space-1); border-bottom: 3px solid var(--rr-rule); }
button { position: relative; min-width: 9rem; padding: var(--space-3) var(--space-5); border: 1px solid var(--rr-line-strong); border-bottom: 0; border-radius: 5px 5px 0 0; background: transparent; color: var(--rr-muted); }
button[aria-selected=true] { background: var(--rr-surface); color: var(--rr-ink); font-weight: var(--weight-strong); }
button[aria-selected=true]::after { content: ''; position: absolute; bottom: -3px; left: 0; right: 0; height: 3px; background: var(--rr-surface); }
button:focus-visible { z-index: 1; }
@media (max-width: 500px) { button { flex: 1; min-width: 0; } }
</style>
