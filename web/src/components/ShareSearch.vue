<script setup lang="ts">
import { ref, watch } from 'vue'
import { ElButton } from 'element-plus'

const props = defineProps<{ link: string; disabled: boolean; problem: string }>()
const copied = ref(false), manual = ref(false)
watch(() => [props.link, props.disabled], () => { copied.value = false; manual.value = false })
async function copy() {
  const link = props.link
  try {
    await navigator.clipboard.writeText(link)
    if (props.link === link && !props.disabled) copied.value = true
  } catch {
    if (props.link === link && !props.disabled) manual.value = true
  }
}
</script>

<template>
  <div class="share-search" data-testid="share-search">
    <ElButton data-testid="copy-search-link" plain :disabled="disabled || !link" @click="copy">Copy search link</ElButton>
    <span v-if="copied" role="status">Link copied.</span>
    <span v-if="problem" data-testid="share-problem" role="status">{{ problem }} The address bar still represents the previous valid search.</span>
    <label v-if="manual" class="manual-link">Copy this link:
      <input data-testid="share-manual-link" aria-label="Search link" readonly :value="link" @focus="($event.target as HTMLInputElement).select()">
    </label>
  </div>
</template>

<style scoped>
.share-search { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-3); margin-top: var(--space-3); color: var(--rr-muted); font: var(--type-helper); }
.manual-link { display: grid; gap: var(--space-1); flex: 1 1 100%; min-width: 0; }
.manual-link input { width: 100%; min-width: 0; padding: var(--space-2); color: var(--rr-ink); background: var(--rr-surface); border: 1px solid var(--rr-line-strong); font: inherit; }
</style>
