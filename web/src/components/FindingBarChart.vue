<script setup lang="ts">
import { barWidth, type FindingBarRow } from '../finding-charts'

withDefaults(defineProps<{
  title: string; rows: FindingBarRow[]; maximum: number; unit: string;
  note?: string; fractionDigits?: number; valueSuffix?: string;
}>(), { note: '', fractionDigits: 0, valueSuffix: '' })
</script>

<template>
  <figure data-testid="bar-chart" class="finding-bar-chart">
    <figcaption data-testid="chart-caption"><strong>{{ title }}</strong><span v-if="note">{{ note }}</span></figcaption>
    <slot name="controls" />
    <div class="bar-axis" data-testid="chart-axis"><span>{{ unit }}</span><span>0{{ valueSuffix }} — {{ maximum.toLocaleString(undefined, { maximumFractionDigits: fractionDigits }) }}{{ valueSuffix }}</span></div>
    <ol class="bar-groups">
      <li v-for="row in rows" :key="row.id" class="bar-group" data-testid="chart-row">
        <div class="bar-label" data-testid="chart-label">{{ row.label }}</div>
        <dl class="bar-series">
          <div v-for="series in row.series" :key="series.label" class="bar-row">
            <dt>{{ series.label }}</dt>
            <dd><span class="bar-track" data-testid="chart-track" aria-hidden="true"><i data-testid="chart-bar" :class="series.tone || 'accent'" :style="{ width: `${barWidth(series.value, maximum)}%` }" /></span><span class="bar-value" data-testid="chart-value">{{ series.value === null ? '—' : `${series.value.toLocaleString(undefined, { minimumFractionDigits: fractionDigits, maximumFractionDigits: fractionDigits })}${valueSuffix}` }}<small v-if="series.detail">{{ series.detail }}</small></span></dd>
          </div>
        </dl>
      </li>
    </ol>
  </figure>
</template>

<style scoped>
.finding-bar-chart { margin: var(--space-5) 0; padding: var(--space-4); border: 1px solid var(--rr-line); background: var(--rr-sunk); }
figcaption { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: var(--space-2); font: var(--type-caption); }
figcaption strong { font: var(--type-control); }
figcaption > span { color: var(--rr-muted); }
.bar-axis { display: flex; justify-content: space-between; flex-wrap: wrap; gap: var(--space-2); margin: var(--space-3) 0; color: var(--rr-muted); font: var(--type-caption); }
.bar-groups { margin: 0; padding: 0; list-style: none; }
.bar-group { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 3fr); gap: var(--space-4); padding: var(--space-3) 0; border-top: 1px solid var(--rr-line); }
.bar-label { font: var(--type-caption); overflow-wrap: anywhere; }
.bar-series { margin: 0; min-width: 0; }
.bar-row { display: grid; grid-template-columns: 7.5rem minmax(0, 1fr); gap: var(--space-2); align-items: center; font: var(--type-caption); }
.bar-row + .bar-row { margin-top: var(--space-2); }
dt { color: var(--rr-muted); }
dd { display: grid; grid-template-columns: minmax(0, 1fr) 8.25rem; align-items: center; gap: var(--space-3); margin: 0; }
.bar-track { display: block; height: .6rem; border-left: 1px solid var(--rr-line-strong); background: var(--rr-line); }
.bar-track i { display: block; height: 100%; background: var(--rr-accent); }
.bar-track .ink { background: var(--rr-ink); }
.bar-track .muted { background: var(--rr-line-strong); }
.bar-value { text-align: right; font-variant-numeric: tabular-nums; }
.bar-value small { display: block; color: var(--rr-muted); font: var(--type-caption); }
@media (max-width: 650px) {
  .bar-group { grid-template-columns: minmax(0, 1fr); gap: var(--space-2); }
  .bar-label { font-weight: var(--weight-strong); }
  .bar-row { grid-template-columns: max-content minmax(0, 1fr); }
  dd { display: contents; }
  .bar-value { grid-column: 2; grid-row: 1; display: flex; flex-wrap: wrap; justify-content: end; gap: 0 var(--space-2); font-size: .75rem; }
  .bar-value small { font-size: .7rem; }
  .bar-track { grid-column: 1 / -1; grid-row: 2; }
}
@media (max-width: 420px) {
  .finding-bar-chart { padding: var(--space-3); }
  .bar-row { font-size: .75rem; }
}
</style>
