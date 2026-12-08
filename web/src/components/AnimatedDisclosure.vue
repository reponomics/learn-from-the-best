<script setup lang="ts">
import { nextTick, onBeforeUnmount, onUpdated, ref } from 'vue'

const props = withDefaults(defineProps<{ label?: string; animated?: boolean }>(), { animated: true })
const emit = defineEmits<{ 'update:open': [boolean] }>()
const open = ref(false)
const details = ref<HTMLDetailsElement>()
const summary = ref<HTMLElement>()
const content = ref<HTMLElement>()
defineExpose({ focus: () => summary.value?.focus() })
let animation: Animation | undefined
let motionPending = false
let motionRevision = 0

function cancelAnimation() {
  if (!animation) return
  animation.onfinish = null
  animation.cancel()
  animation = undefined
}

function finishMotion() {
  if (!details.value) return
  details.value.open = open.value
  cancelAnimation()
  details.value.style.overflow = ''
}

function animateHeight(from: number) {
  const element = details.value
  if (!element || !summary.value || !content.value) return
  cancelAnimation()
  if (!props.animated || !element.animate || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    finishMotion()
    return
  }
  const style = getComputedStyle(element)
  const inset = ['padding-top', 'padding-bottom', 'border-top-width', 'border-bottom-width']
    .reduce((sum, property) => sum + (parseFloat(style.getPropertyValue(property)) || 0), 0)
  const to = summary.value.offsetHeight + inset + (open.value ? content.value.offsetHeight : 0)
  element.style.overflow = 'hidden'
  animation = element.animate([{ height: `${from}px` }, { height: `${to}px` }], {
    duration: 180, easing: 'ease-out',
  })
  animation.onfinish = finishMotion
}

async function expandOrCollapse() {
  const element = details.value
  if (!element) return
  const from = element.getBoundingClientRect().height
  const revision = ++motionRevision
  open.value = !open.value
  cancelAnimation()
  emit('update:open', open.value)
  if (!props.animated) {
    motionPending = false
    finishMotion()
    return
  }
  motionPending = true
  // Native content stays visible until the closing animation finishes.
  element.open = true
  await nextTick()
  if (revision !== motionRevision) return
  motionPending = false
  animateHeight(from)
}

function toggle(event: Event) {
  if (motionPending || animation) return
  const next = (event.target as HTMLDetailsElement).open
  if (next === open.value) return
  open.value = next
  emit('update:open', next)
}

// Asynchronous slot content can arrive before the opening animation finishes.
onUpdated(() => {
  if (!motionPending && animation && open.value && details.value) {
    animateHeight(details.value.getBoundingClientRect().height)
  }
})
onBeforeUnmount(() => {
  ++motionRevision
  cancelAnimation()
})
</script>

<template>
  <details ref="details" class="animated-disclosure" @toggle="toggle">
    <summary data-testid="disclosure-toggle" ref="summary" @click.prevent="expandOrCollapse"><slot name="summary" :open="open">{{ label }}</slot></summary>
    <div ref="content" class="disclosure-content" data-testid="disclosure-content"><slot /></div>
  </details>
</template>

<style scoped>
.animated-disclosure { min-width: 0; display: flow-root; }
summary { cursor: pointer; display: flex; flex-wrap: wrap; gap: 0 var(--space-3); align-items: baseline; font: var(--type-control); color: var(--rr-muted); overflow-wrap: anywhere; list-style: none; padding: var(--space-1) var(--control-inset); }
summary::-webkit-details-marker { display: none; }
summary::before { content: '▸'; color: var(--rr-accent); }
details[open] > summary::before { content: '▾'; }
.disclosure-content { display: flow-root; }
</style>
