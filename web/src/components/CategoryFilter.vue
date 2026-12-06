<script setup lang="ts">
import { ElButton } from 'element-plus'
import { onMounted, onScopeDispose, ref } from 'vue'
import { ElSelect, ElOption, ElOptionGroup } from 'element-plus'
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
onMounted(load)
onScopeDispose(() => controller.abort())
</script>
<template>
  <div class="category-filter">
    <label for="filter-category" class="category-label">Category</label>
    <ElSelect id="filter-category" data-testid="filter-category" :model-value="props.modelValue" multiple filterable collapse-tags collapse-tags-tooltip :max-collapse-tags="1" :disabled="busy || Boolean(error)" :loading="busy" :placeholder="busy ? 'Loading categories…' : 'All categories'" aria-label="Category" :show-arrow="false" @update:model-value="emit('update:modelValue', $event)">
      <ElOptionGroup v-for="track in ['metal', 'baseline']" :key="track" :label="track === 'metal' ? 'Metal' : 'Baseline'">
        <ElOption v-for="category in categories.filter(item => item.track === track)" :key="category.id" :label="category.label" :value="category.id" />
      </ElOptionGroup>
    </ElSelect>
    <p v-if="error" role="alert">{{ error }} <ElButton link type="primary" data-testid="categories-retry" @click="load">Retry categories</ElButton></p>

  </div>
</template>
<style scoped>
.category-filter { min-width: 0; }
.category-label { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
.el-select { width: 100%; }
p { margin: var(--space-1) 0 0; font: var(--type-helper); color: var(--rr-muted); }

</style>
