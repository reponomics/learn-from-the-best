<script setup lang="ts">
import { ElButton } from 'element-plus'
import { computed } from 'vue'
import { barWidth, CHART_ROW_LIMIT } from '../finding-charts'
import { criterionLabel } from '../findings'
import type { MappingPair } from '../mapping-findings-types'
import type { MappingSort } from '../mapping-findings'
import type { SortDirection } from '../useTableSort'
import FindingSortControls from './FindingSortControls.vue'

const props = withDefaults(defineProps<{ rows: MappingPair[]; sort?: MappingSort; direction?: SortDirection }>(), { sort: 'comparable', direction: 'descending' })
const emit = defineEmits<{ select: [MappingPair]; sort: [MappingSort] }>()
const options = [{ value: 'comparable', label: 'Compared' }, { value: 'agree', label: 'Agree' }, { value: 'disagree', label: 'Differ' }]
const leading = computed(() => props.rows.slice(0, CHART_ROW_LIMIT))
function percentage(count: number, total: number) { return total ? `${(count / total * 100).toFixed(1)}%` : '—' }
</script>

<template>
  <figure v-if="leading.length" class="mapping-chart" data-testid="mapping-chart">
    <figcaption><strong>Mapped answers: agreement and difference</strong><span>First {{ leading.length }} pairs in the current order</span></figcaption>
    <FindingSortControls :sort="sort" :direction="direction" :options="options" @select="emit('sort', $event as MappingSort)" />
    <div class="mapping-chart-scale"><span>Share of comparable assessments</span><span>0% — 100%</span></div>
    <ol>
      <li data-testid="mapping-chart-row" v-for="row in leading" :key="row.id">
        <ElButton link native-type="button" class="mapping-chart-pair" data-testid="mapping-chart-select" :aria-label="`Compare ${row.source.label} and ${row.target.label}`" @click="emit('select', row)">{{ row.source.label }} → {{ criterionLabel(row.target.label) }}</ElButton>
        <div class="mapping-chart-track" data-testid="mapping-chart-track" aria-hidden="true"><span data-testid="mapping-chart-segment" class="agree" :style="{ width: `${barWidth(row.counts.agree, row.counts.comparable)}%` }" /><span data-testid="mapping-chart-segment" class="differ" :style="{ width: `${barWidth(row.counts.disagree, row.counts.comparable)}%` }" /></div>
        <dl><div><dt><i class="agree" aria-hidden="true" />Agree</dt><dd>{{ row.counts.agree.toLocaleString() }} · {{ percentage(row.counts.agree, row.counts.comparable) }}</dd></div><div><dt><i class="differ" aria-hidden="true" />Differ</dt><dd>{{ row.counts.disagree.toLocaleString() }} · {{ percentage(row.counts.disagree, row.counts.comparable) }}</dd></div><div><dt>Compared</dt><dd>{{ row.counts.comparable.toLocaleString() }}</dd></div></dl>
      </li>
    </ol>
  </figure>
</template>

<style scoped>
.mapping-chart { margin: var(--space-5) 0; padding: var(--space-4); border: 1px solid var(--rr-line); background: var(--rr-sunk); }
figcaption { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: var(--space-2); font: var(--type-caption); }
figcaption strong { font: var(--type-control); }
figcaption > span { color: var(--rr-muted); }
.mapping-chart-scale { display: flex; justify-content: space-between; flex-wrap: wrap; gap: var(--space-2); margin: var(--space-3) 0; color: var(--rr-muted); font: var(--type-caption); }
ol { list-style: none; margin: 0; padding: 0; }
li { padding: var(--space-3) 0; border-top: 1px solid var(--rr-line); }
.mapping-chart-pair { border: 0; background: none; padding: 0; font: var(--type-caption); color: var(--rr-ink); text-align: left; text-decoration: underline; text-underline-offset: 3px; overflow-wrap: anywhere; }
.mapping-chart-track { display: flex; height: .75rem; margin: var(--space-2) 0; background: var(--rr-line); border-left: 1px solid var(--rr-line-strong); }
.agree { background: var(--rr-line-strong); }
.differ { background: var(--rr-accent); }
.mapping-chart-track .differ { box-shadow: inset 1px 0 var(--rr-surface); }
dl { display: flex; justify-content: space-between; flex-wrap: wrap; gap: var(--space-1) var(--space-3); margin: 0; font: var(--type-caption); }
dl > div { display: flex; gap: var(--space-2); }
dt { color: var(--rr-muted); }
dt i { display: inline-block; width: .5rem; height: .5rem; margin-right: var(--space-1); }
dd { margin: 0; font-variant-numeric: tabular-nums; }
@media (max-width: 500px) {
  .mapping-chart { padding: var(--space-3); }
  dl { font-size: .75rem; }
}
</style>
