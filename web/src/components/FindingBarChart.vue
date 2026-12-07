<script setup lang="ts">
import { barWidth, type FindingBarRow } from '../finding-charts'

withDefaults(defineProps<{
  title: string; rows: FindingBarRow[]; maximum: number; unit: string;
  note?: string; fractionDigits?: number; valueSuffix?: string;
}>(), { note: '', fractionDigits: 0, valueSuffix: '' })
</script>

<template>
  <figure data-testid="bar-chart" class="finding-bar-chart study-figure">
    <figcaption data-testid="chart-caption"><strong>{{ title }}</strong><span v-if="note">{{ note }}</span></figcaption>
    <slot name="controls" />
    <div v-if="valueSuffix !== '%' || maximum !== 100" class="bar-axis" data-testid="chart-axis"><span>{{ unit }}</span><span>0{{ valueSuffix }} — {{ maximum.toLocaleString(undefined, { maximumFractionDigits: fractionDigits }) }}{{ valueSuffix }}</span></div>
    <ol class="bar-groups">
      <li v-for="row in rows" :key="row.id" class="bar-group" data-testid="chart-row">
        <div class="bar-label study-chart-label" data-testid="chart-label">{{ row.label }}</div>
        <dl class="bar-series">
          <div v-for="series in row.series" :key="series.label" class="bar-row">
            <dt>{{ series.label }}</dt>
            <dd><span class="bar-track study-chart-track" data-testid="chart-track" aria-hidden="true"><i data-testid="chart-bar" :class="series.tone || 'accent'" :style="{ width: `${barWidth(series.value, maximum)}%` }" /></span><span class="bar-value study-chart-value" data-testid="chart-value"><span class="bar-number">{{ series.value === null ? '—' : `${series.value.toLocaleString(undefined, { minimumFractionDigits: fractionDigits, maximumFractionDigits: fractionDigits })}${valueSuffix}` }}</span><span v-if="series.detail" class="bar-count study-chart-count">{{ series.detail }}</span></span></dd>
          </div>
        </dl>
      </li>
    </ol>
  </figure>
</template>

<style scoped>
.bar-axis { display: flex; justify-content: space-between; flex-wrap: wrap; gap: var(--space-2); margin: var(--space-4) 0 var(--space-2); color: var(--rr-muted); font: var(--type-control); font-variant-numeric: tabular-nums; }
.bar-groups { margin: var(--space-4) 0 0; padding: 0; list-style: none; }
.bar-group { display: grid; grid-template-columns: minmax(10rem, 1fr) minmax(0, 3fr); gap: var(--space-4); padding: var(--space-5) 0; border-top: 1px solid var(--rr-line); }
.bar-group:first-child { padding-top: var(--space-3); }
.bar-group:last-child { padding-bottom: 0; }
.bar-label { overflow-wrap: anywhere; }
.bar-series { margin: 0; min-width: 0; }
.bar-row { display: grid; grid-template-columns: 6.5rem minmax(0, 1fr); gap: var(--space-2); align-items: center; font: var(--type-control); }
.bar-row + .bar-row { margin-top: var(--space-3); }
dt { color: var(--rr-muted); }
dd { display: grid; grid-template-columns: minmax(0, 1fr) 11rem; align-items: center; gap: var(--space-3); margin: 0; }
.bar-track i { display: block; height: 100%; background: var(--rr-chart-primary); }
.bar-track .ink { background: var(--rr-chart-ink); }
.bar-track .muted { background: var(--rr-chart-secondary); }
.bar-value { text-align: right; }
.bar-count { display: block; }
@media (max-width: 760px) {
  .bar-group { grid-template-columns: minmax(0, 1fr); gap: var(--space-2); }
  .bar-row { grid-template-columns: max-content minmax(0, 1fr); gap: var(--space-1) var(--space-2); align-items: baseline; }
  dd, .bar-value { display: contents; }
  .bar-number { grid-column: 2; grid-row: 1; text-align: right; }
  .bar-count { grid-column: 1 / -1; grid-row: 2; text-align: right; }
  .bar-track { grid-column: 1 / -1; grid-row: 3; }
}
</style>
