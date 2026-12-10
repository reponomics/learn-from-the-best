<script setup lang="ts">
import { criterionDescription } from '../criterion-rules'
import { ElButton } from 'element-plus'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import AnimatedDisclosure from './AnimatedDisclosure.vue'
import CriterionRules from './CriterionRules.vue'
import type { CriterionRuleMetadata } from '../criterion-rules'

const props = defineProps<{ criterion: string; level?: string }>()
type Variant = Partial<CriterionRuleMetadata> & { level: string; description: string; details?: string; description_html?: string; details_html?: string }
type CriterionResponse = { variants: Variant[] }
const variants = ref<Variant[]>([])
const displayedVariants = computed(() => variants.value.filter(variant => !props.level || variant.level === props.level))
const loading = ref(false)
const loaded = ref(false)
const error = ref('')
const open = ref(false)
let controller: AbortController | undefined

async function loadCriterion() {
  if (loaded.value || loading.value) return
  controller = new AbortController()
  const request = controller
  loading.value = true
  error.value = ''
  try {
    const response = await fetch(`/api/criterion?${new URLSearchParams({ id: props.criterion })}`, { signal: request.signal })
    if (!response.ok) throw new Error('Criterion unavailable')
    const data = await response.json() as CriterionResponse
    if (request.signal.aborted) return
    variants.value = data.variants
    loaded.value = true
  } catch {
    if (!request.signal.aborted) error.value = 'Could not load the criterion.'
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}

function toggle(value: boolean) {
  open.value = value
  if (value) void loadCriterion()
}

watch(() => props.criterion, () => {
  controller?.abort()
  variants.value = []
  loaded.value = false
  loading.value = false
  error.value = ''
  if (open.value) void loadCriterion()
})
onBeforeUnmount(() => controller?.abort())
</script>

<template>
  <AnimatedDisclosure data-testid="criterion-details" class="criterion-details" @update:open="toggle">
    <template #summary><span class="criterion-id">{{ criterion }}</span><span class="read-label">Read criterion</span></template>
    <div class="criterion-body">
      <slot />
      <p v-if="loading" role="status">Loading criterion…</p>
      <p v-else-if="error" role="alert">{{ error }} <ElButton link type="primary" data-testid="criterion-retry" @click="loadCriterion">Retry</ElButton></p>
      <p v-else-if="loaded && !displayedVariants.length">Reference wording is unavailable for this criterion. It may have been retired.</p>
      <section data-testid="criterion-variant" v-for="variant in displayedVariants" :key="variant.level">
        <h4>{{ variant.level.replace('baseline-', 'Baseline ') }}</h4>
        <!-- HTML fields are rebuilt through the server's reference-only tag/link allowlist. -->
        <div v-if="variant.description_html" class="reference-prose" data-testid="criterion-description" v-html="criterionDescription(variant.description_html, variant)" />
        <p v-else>{{ criterionDescription(variant.description, variant) }}</p>
        <CriterionRules :rules="variant" />
        <div v-if="variant.details_html" class="reference-prose" data-testid="criterion-guidance" v-html="variant.details_html" />
        <p v-else-if="variant.details">{{ variant.details }}</p>
      </section>
    </div>
  </AnimatedDisclosure>
</template>

<style scoped>
.criterion-details { min-width: 0; margin-top: var(--space-1); display: flow-root; }
.criterion-id { min-width: 0; }
.read-label { font: var(--type-helper); color: var(--rr-accent); }
.criterion-body { background: var(--rr-sunk); border: 1px solid var(--rr-line); padding: var(--space-3); margin: var(--space-2) 0 var(--space-4); font: var(--type-body); }
.criterion-body p { margin: 0 0 var(--space-2); white-space: pre-wrap; overflow-wrap: anywhere; }
.reference-prose { margin: 0 0 var(--space-2); overflow-wrap: anywhere; }
.reference-prose :deep(p), .reference-prose :deep(ul), .reference-prose :deep(ol) { margin: var(--space-2) 0; }
.reference-prose :deep(ul), .reference-prose :deep(ol) { padding-left: var(--space-5); }
.reference-prose :deep(code) { font: var(--type-control); }
.reference-prose :deep(pre) { white-space: pre-wrap; }
.reference-prose :deep(:last-child) { margin-bottom: 0; }
h4 { margin: var(--space-3) 0 var(--space-1); font: var(--type-label); letter-spacing: var(--tracking-label); text-transform: uppercase; color: var(--rr-accent); }
.criterion-body > :last-child, .criterion-body section:last-child > :last-child { margin-bottom: 0; }
section:first-of-type h4 { margin-top: 0; }

</style>
