<script setup lang="ts">
import { onMounted, onScopeDispose, ref } from 'vue'
import { request } from '../api'

const props = defineProps<{ modelValue: string[] }>()
const emit = defineEmits<{ 'update:modelValue': [string[]] }>()
interface Category { id: string; label: string; track: string }
const categories = ref<Category[]>([]), busy = ref(true), error = ref('')
const controller = new AbortController()
async function load() {
  busy.value = true; error.value = ''
  try {
    const result = await request<{ categories: Category[] }>('/api/categories', controller.signal)
    categories.value = result.categories || []
  } catch (e) { if (!controller.signal.aborted) error.value = (e as Error).message }
  finally { busy.value = false }
}
function choose(event: Event) {
  const select = event.target as HTMLSelectElement
  if (select.value) emit('update:modelValue', [...props.modelValue, select.value])
  select.value = ''
}
onMounted(load)
onScopeDispose(() => controller.abort())
</script>
<template>
  <div class="category-filter">
    <label for="filter-category" class="category-label">Category</label>
    <div class="category-select">
    <select id="filter-category" data-testid="filter-category" :disabled="busy || Boolean(error)" value="" @change="choose">
      <option value="">{{ busy ? 'Loading categories…' : modelValue.length ? 'Add a category…' : 'All categories' }}</option>
      <optgroup v-for="track in ['metal', 'baseline']" :key="track" :label="track === 'metal' ? 'Metal' : 'Baseline'">
        <option v-for="category in categories.filter(item => item.track === track)" :key="category.id" :value="category.id" :disabled="modelValue.includes(category.id)">{{ category.label }}</option>
      </optgroup>
    </select>
    <svg class="category-arrow" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4" /></svg>
    </div>
    <p v-if="error" role="alert">{{ error }} <button data-testid="categories-retry" type="button" @click="load">Retry categories</button></p>

  </div>
</template>
<style scoped>
.category-filter { min-width: 0; }
.category-label { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
.category-select { position: relative; }
select { appearance: none; display: block; width: 100%; min-width: 0; padding: var(--space-1) var(--space-6) var(--space-1) var(--space-2); font: var(--type-control); line-height: inherit; background: var(--rr-sunk); color: var(--rr-ink); border: 1px solid var(--rr-line-strong); border-radius: 2px; cursor: pointer; text-overflow: ellipsis; }
select:hover:not(:disabled) { border-color: var(--rr-ink); }
select:disabled { color: var(--rr-muted); cursor: wait; }
.category-arrow { pointer-events: none; position: absolute; right: var(--space-2); top: 50%; transform: translateY(-50%); width: 16px; height: 16px; fill: none; stroke: var(--rr-muted); stroke-width: 1.5; }
p { margin: var(--space-1) 0 0; font: var(--type-helper); color: var(--rr-muted); }
p button { border: 0; padding: 0; background: none; color: var(--rr-accent); font: inherit; text-decoration: underline; text-underline-offset: 3px; }
@media (pointer: coarse) { select { min-height: 44px; } }
</style>
