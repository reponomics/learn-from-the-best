<script setup lang="ts">
import { ElButton } from 'element-plus'
import { computed } from 'vue'
import { RESPONSE_EXCERPT_LENGTH, RESPONSE_MATCH_CONTEXT } from '../response-display'

const props = withDefaults(defineProps<{ text: string; query?: string; expanded?: boolean }>(), {
  query: '', expanded: false,
})
const emit = defineEmits<{ 'update:expanded': [boolean] }>()
const excerpt = computed(() => {
  // ASCII-only highlighting avoids incorrect offsets from Unicode case folding.
  // eslint-disable-next-line no-control-regex -- The complete ASCII range intentionally includes control characters.
  const ascii = /^[\x00-\x7f]*$/.test(props.text + props.query)
  const match = ascii && props.query ? props.text.toLowerCase().indexOf(props.query.toLowerCase()) : -1
  const collapsedStart = Math.max(0, match - RESPONSE_MATCH_CONTEXT)
  const collapsedEnd = Math.min(props.text.length, Math.max(collapsedStart + RESPONSE_EXCERPT_LENGTH, match + props.query.length))
  const start = props.expanded ? 0 : collapsedStart
  const end = props.expanded ? props.text.length : collapsedEnd
  return {
    canExpand: collapsedStart > 0 || collapsedEnd < props.text.length,
    leading: start > 0, trailing: end < props.text.length,
    before: props.text.slice(start, match < 0 ? end : match),
    match: match < 0 ? '' : props.text.slice(match, match + props.query.length),
    after: match < 0 ? '' : props.text.slice(match + props.query.length, end),
  }
})
const truncated = computed(() => excerpt.value.leading || excerpt.value.trailing)
function expand(event: MouseEvent | KeyboardEvent) {
  if (!truncated.value) return
  if (event instanceof MouseEvent && window.getSelection()?.isCollapsed === false) return
  event.preventDefault()
  emit('update:expanded', true)
}
</script>

<template>
  <p class="response-text" data-testid="response-text" :class="{ truncated }" :role="truncated ? 'button' : undefined" :tabindex="truncated ? 0 : undefined" :aria-label="truncated ? 'Read full response' : undefined" @click="expand" @keydown.enter="expand" @keydown.space="expand"><span v-if="excerpt.leading">…</span>{{ excerpt.before }}<mark v-if="excerpt.match">{{ excerpt.match }}</mark>{{ excerpt.after }}<span v-if="excerpt.trailing">…</span></p>
  <ElButton link type="primary" v-if="excerpt.canExpand" class="expand-button" data-testid="response-expand" :aria-expanded="expanded" @click="emit('update:expanded', !expanded)">{{ expanded ? 'Show less' : 'Read full response' }}</ElButton>
</template>

<style scoped>
.response-text { white-space: pre-wrap; overflow-wrap: anywhere; margin: 0 calc(-1 * var(--card-inset)); padding: 0 var(--card-inset) 1px; font: var(--type-body); background-image: repeating-linear-gradient(to bottom, transparent 0, transparent calc(1lh - 1px), var(--rr-faint) calc(1lh - 1px), var(--rr-faint) 1lh); }
.response-text.truncated { cursor: pointer; }
.expand-button { margin-top: var(--space-2); padding: 0; background: transparent; border: 0; color: var(--rr-accent); font: var(--type-control); text-decoration: underline; text-underline-offset: 3px; }
</style>
