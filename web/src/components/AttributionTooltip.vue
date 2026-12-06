<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { ElTooltip, type TooltipInstance } from 'element-plus'

const props = defineProps<{ text: string }>()
const credit = computed(() => props.text.replace(/^(\s*)Please credit\s+/i, '$1'))
const tooltip = ref<TooltipInstance>()
function dismiss(event: KeyboardEvent) { if (event.key === 'Escape') tooltip.value?.hide() }
function listen() { document.addEventListener('keydown', dismiss) }
function stopListening() { document.removeEventListener('keydown', dismiss) }
onBeforeUnmount(stopListening)
</script>

<template>
  <ElTooltip
    ref="tooltip"
    :trigger="['hover', 'focus']"
    :trigger-keys="[]"
    :content="credit"
    :show-after="120"
    :hide-after="0"
    :show-arrow="false"
    effect="light"
    popper-class="assessment-tooltip attribution-tooltip"
    @before-show="listen"
    @hide="stopListening"
  >
    <button type="button" data-testid="response-attribution" class="attribution-trigger" aria-label="Attribution" :aria-description="credit" @click="tooltip?.onOpen()">
      <span class="attribution-label">Attribution</span>
      <svg class="attribution-icon" viewBox="0 0 20 20" fill="none" aria-hidden="true"><circle cx="10" cy="10" r="7.5" stroke="currentColor" stroke-width="1.5" /><path d="M10 9v5" stroke="currentColor" stroke-width="1.5" /><circle cx="10" cy="6" r="1" fill="currentColor" /></svg>
    </button>
  </ElTooltip>
</template>

<style scoped>
.attribution-trigger { border: 0; padding: 4px 0; background: transparent; color: var(--rr-muted); font: inherit; text-decoration: underline dotted; text-underline-offset: 3px; cursor: pointer; }
.attribution-trigger:hover { color: var(--rr-accent); }
.attribution-icon { display: none; }
@media (max-width: 600px) {
  .attribution-trigger { display: inline-flex; align-items: center; justify-content: center; flex: 0 0 24px; min-height: 44px; padding: 0; text-decoration: none; }
  .attribution-label { display: none; }
  .attribution-icon { display: block; width: 18px; height: 18px; }
}
@media (pointer: coarse) { .attribution-trigger { min-height: 44px; } }
</style>
