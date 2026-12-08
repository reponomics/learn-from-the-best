<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { ElButton, type ButtonInstance } from 'element-plus'

const props = defineProps<{ link: string; disabled: boolean; problem: string }>()
const copied = ref(false), manual = ref(false)
const copyButton = ref<ButtonInstance>()
const manualInput = ref<HTMLInputElement>()
watch(() => [props.link, props.disabled], () => { copied.value = false; manual.value = false })
async function copy() {
  const link = props.link
  try {
    await navigator.clipboard.writeText(link)
    if (props.link === link && !props.disabled) copied.value = true
  } catch {
    if (props.link === link && !props.disabled) {
      manual.value = true
      await nextTick()
      manualInput.value?.focus()
    }
  }
}
function dismissManual() {
  manual.value = false
  copyButton.value?.ref?.focus()
}
</script>

<template>
  <div class="share-search" data-testid="share-search">
    <ElButton ref="copyButton" data-testid="copy-search-link" text :disabled="disabled || !link" :aria-label="copied ? 'Link copied.' : 'Copy search link'" :title="copied ? 'Link copied.' : 'Copy search link'" @click="copy"><svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path v-if="copied" d="m4 10 4 4 8-8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" /><path v-else d="m8 12 4-4M6 9l-2 2a3 3 0 0 0 4 4l2-2M10 7l2-2a3 3 0 0 1 4 4l-2 2" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" /></svg><span class="copy-label">{{ copied ? 'Link copied.' : 'Copy search link' }}</span></ElButton>
    <span class="copy-status" role="status">{{ copied ? 'Link copied.' : '' }}</span>
    <span v-if="problem" data-testid="share-problem" role="status">{{ problem }} The address bar still represents the previous valid search.</span>
    <div v-if="manual" class="manual-link" role="group" aria-label="Search link" @keydown.esc.stop.prevent="dismissManual">
      <input ref="manualInput" data-testid="share-manual-link" aria-label="Search link" readonly :value="link" @focus="($event.target as HTMLInputElement).select()">
      <ElButton text aria-label="Close search link" title="Close search link" @click="dismissManual">×</ElButton>
    </div>
  </div>
</template>

<style scoped>
.share-search { display: flex; flex-wrap: wrap; justify-content: flex-end; align-items: center; gap: var(--space-2); min-width: 0; color: var(--rr-muted); font: var(--type-caption); }
.share-search > .el-button { flex: none; min-width: 144px; gap: var(--space-1); color: var(--rr-accent); }
.copy-status { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.share-search > [data-testid="share-problem"], .manual-link { position: absolute; z-index: 2; top: calc(100% + var(--space-1)); right: 0; width: min(100%, 32rem); padding: var(--space-3); border: 1px solid var(--rr-line-strong); border-radius: var(--card-radius); background: var(--rr-surface); }
.manual-link { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: var(--space-1); min-width: 0; }
.manual-link input { width: 100%; min-width: 0; padding: var(--space-2); color: var(--rr-ink); background: var(--rr-surface); border: 1px solid var(--rr-line-strong); font: inherit; }
@media (max-width: 900px) {
  .share-search > .el-button { min-width: 36px; width: 36px; height: 44px; }
  .copy-label { display: none; }
  .share-search > .el-button svg { width: 20px; height: 20px; }
}
</style>
