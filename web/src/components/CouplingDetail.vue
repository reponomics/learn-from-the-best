<script setup lang="ts">
import { criterionDescription } from '../criterion-rules'
import { ElButton } from 'element-plus'
import { FINDING_EVIDENCE_ENABLED } from '../finding-features'
import { computed } from 'vue'
import type { CouplingDetail, CouplingFilter } from '../coupling-findings-types'
const props = defineProps<{ detail: CouplingDetail }>()
const emit = defineEmits<{ inspect: [CouplingFilter] }>()
const conditionals = computed(() => {
  const p = props.detail.pair, c = p.cells
  return [
    { label: 'A Met → B Met', value: p.conditional.b_met_given_a_met, n: c[0] + c[1] },
    { label: 'A Unmet → B Unmet', value: p.conditional.b_unmet_given_a_unmet, n: c[2] + c[3] },
    { label: 'B Met → A Met', value: p.conditional.a_met_given_b_met, n: c[0] + c[2] },
    { label: 'B Unmet → A Unmet', value: p.conditional.a_unmet_given_b_unmet, n: c[1] + c[3] },
  ]
})
</script>

<template>
  <div class="coupling-detail-body">
    <div class="criterion-definitions"><section v-for="(criterion, index) in [detail.pair.a_definition, detail.pair.b_definition]" :key="criterion.id"><h4>{{ index ? 'B' : 'A' }} · {{ criterion.label }}</h4><p class="levels">{{ criterion.levels.join(' · ') }}</p><template v-for="wording in criterion.wording || [{ level: '', description: criterion.description, met_url_required: criterion.met_url_required }]" :key="wording.level"><p v-if="criterion.wording && criterion.wording.length > 1" class="levels">{{ wording.level }}</p><p>{{ criterionDescription(wording.description, wording) }}</p></template></section></div>
    <p><strong>{{ detail.pair.n.toLocaleString() }} comparable assessments</strong> · φ {{ detail.pair.phi?.toFixed(4) ?? 'undefined' }} · {{ detail.pair.agreement_percent?.toFixed(2) ?? '—' }}% agreement.</p>
    <div class="conditional-bars" data-testid="conditional-bars"><h4>Does knowing one answer help?</h4><p>Share giving the matching answer, conditional on the answer at the left. These are observed proportions in this snapshot.</p><div v-for="row in conditionals" :key="row.label" class="conditional-row"><span>{{ row.label }}</span><div class="conditional-track" aria-hidden="true"><span :style="{ width: `${row.value || 0}%` }" /></div><strong>{{ row.value?.toFixed(1) ?? '—' }}%</strong><small>n = {{ row.n.toLocaleString() }}</small></div><p class="conditional-scale">Bars run from 0% to 100%. High agreement alone can reflect the prevalence of Met; φ accounts for the two answer distributions.</p></div>
    <table class="coupling-matrix" data-testid="coupling-matrix"><caption>Full answer combinations · {{ detail.pair.population.toLocaleString() }} assessments. Rows are A; columns are B. ? means unanswered. {{ detail.pair.excluded.toLocaleString() }} assessments are excluded from the binary comparison because at least one answer is N/A or unanswered.</caption><thead><tr><th scope="col">A ↓ / B →</th><th v-for="status in detail.pair.matrix.statuses" :key="status" scope="col" :aria-label="status === '?' ? 'Unanswered' : undefined">{{ status }}</th></tr></thead><tbody><tr v-for="(a, i) in detail.pair.matrix.statuses" :key="a"><th scope="row" :aria-label="a === '?' ? 'Unanswered' : undefined">{{ a }}</th><td v-for="(b, j) in detail.pair.matrix.statuses" :key="b"><ElButton link :data-testid="`coupling-cell-${a}-${b}`" v-if="FINDING_EVIDENCE_ENABLED && detail.pair.matrix.cells[i]![j]" native-type="button" :aria-label="`Inspect A ${a} / B ${b}: ${detail.pair.matrix.cells[i]![j]} assessments`" @click="emit('inspect', { outcome: 'all', a_status: a, b_status: b })">{{ detail.pair.matrix.cells[i]![j]!.toLocaleString() }}</ElButton><span v-else>{{ detail.pair.matrix.cells[i]![j]!.toLocaleString() }}</span></td></tr></tbody></table>
  </div>
</template>

<style scoped>
.criterion-definitions { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-5); margin-top: var(--space-4); }.criterion-definitions section { min-width: 0; }h4 { margin: 0; font: var(--type-control); overflow-wrap: anywhere; }.levels { font: var(--type-caption); color: var(--rr-muted); margin: var(--space-2) 0; }
.conditional-bars { border: 1px solid var(--rr-line); padding: var(--space-4); margin: var(--space-5) 0; }.conditional-bars > p { color: var(--rr-muted); font: var(--type-helper); }.conditional-row { display: grid; grid-template-columns: 11rem 1fr 4.5rem 6rem; align-items: center; gap: var(--space-3); margin: var(--space-3) 0; font: var(--type-caption); }.conditional-track { height: .8rem; background: var(--rr-line); }.conditional-track span { display: block; height: 100%; background: var(--rr-accent); transition: width .2s; }.conditional-row small { font: inherit; color: var(--rr-muted); }.conditional-scale { margin-bottom: 0; }
.coupling-matrix { width: 100%; table-layout: fixed; border-collapse: collapse; }.coupling-matrix caption { text-align: left; margin-bottom: var(--space-3); color: var(--rr-muted); }.coupling-matrix th, .coupling-matrix td { padding: var(--space-3) var(--space-2); border-bottom: 1px solid var(--rr-line); text-align: left; font: var(--type-caption); }.coupling-matrix thead { border-bottom: 2px solid var(--rr-rule); }.coupling-matrix button { border: 0; padding: 0; background: none; color: var(--rr-accent); text-decoration: underline; font: inherit; }
@media (max-width: 600px) { .criterion-definitions { grid-template-columns: 1fr; gap: var(--space-3); }.conditional-row { grid-template-columns: 1fr 4rem; gap: var(--space-2); }.conditional-track { grid-column: 1; grid-row: auto; }.conditional-row > span { grid-column: 1 / 3; }.conditional-row small { grid-column: 1 / 3; }.coupling-matrix th, .coupling-matrix td { padding: var(--space-3) var(--space-1); font-size: .75rem; } }
@media (prefers-reduced-motion: reduce) { .conditional-track span { transition: none; } }
:is(.coupling-matrix, .conditional-row) :is(th, td, button, span, strong, small, dd) { font-variant-numeric: tabular-nums; }
</style>
