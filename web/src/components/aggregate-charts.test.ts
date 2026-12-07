import FindingSelect from './FindingSelect.vue'
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { barWidth, CHART_ROW_LIMIT } from '../finding-charts'
import type { FindingRow } from '../findings-types'
import type { LanguageFindingsResult, LanguageRow } from '../language-findings-types'
import type { MappingPair } from '../mapping-findings-types'
import FindingBarChart from './FindingBarChart.vue'
import RequirementChart from './RequirementChart.vue'
import LanguageChart from './LanguageChart.vue'
import MappingChart from './MappingChart.vue'

function requirement(criterion: string, projects: number, sole: number): FindingRow {
  return { criterion, projects, sole_remaining: sole, percent_of_cohort: null, description: '', reasons: {} }
}
function language(id: string, counts: number[]): LanguageRow {
  const entry = (projects: number) => ({ projects, percent: null, rank: null })
  return { id, label: id, levels: { passing: entry(counts[0]!), silver: entry(counts[1]!), gold: entry(counts[2]!) } }
}
function cohorts(): LanguageFindingsResult['cohorts'] {
  const group = (projects: number) => ({ projects, reported: projects, unknown: 0, none: 0, labels: 1 })
  return { passing: group(1_000), silver: group(100), gold: group(10) }
}
function mapping(id: string, agree: number, disagree: number): MappingPair {
  const criterion = (name: string) => ({ id: name, label: name, description: '', levels: [] })
  return {
    id, source: criterion(`baseline_${id}`), target: criterion(`target_${id}`), rules: [],
    counts: { comparable: agree + disagree, agree, disagree, population: 2_000, marked_excluded: 0, no_source: 0, skipped: 0, missing_target: 0, marked: 0 },
    agreement_percent: null, disagreement_percent: null,
  }
}

describe('aggregate chart scales', () => {
  it('keeps bars on a zero-based bounded scale and handles missing denominators', () => {
    expect(barWidth(25, 100)).toBe(25)
    expect(barWidth(25, 50)).toBe(50)
    expect(barWidth(null, 100)).toBe(0)
    expect(barWidth(25, 0)).toBe(0)
    expect(barWidth(-10, 100)).toBe(0)
    expect(barWidth(200, 100)).toBe(100)
  })

  it('provides visible data labels independently of decorative bars', async () => {
    const wrapper = mount(FindingBarChart, { props: {
      title: 'Assessments affected', maximum: 100, unit: 'Share', fractionDigits: 1, valueSuffix: '%',
      rows: [{ id: 'a', label: 'Passing', series: [{ label: 'Affected', value: 12.34, detail: '123 / 1,000' }, { label: 'Missing', value: null }] }],
    } })
    expect(wrapper.get('[data-testid="chart-caption"]').text()).toBe('Assessments affected')
    expect(wrapper.find('[data-testid="chart-axis"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="chart-track"]').attributes('aria-hidden')).toBe('true')
    expect(wrapper.get('[data-testid="chart-bar"]').attributes('style')).toBe('width: 12.34%;')
    expect(wrapper.get('[data-testid="chart-value"]').text()).toContain('12.3%')
    expect(wrapper.get('[data-testid="chart-value"]').text()).toContain('123 / 1,000')
    expect(wrapper.findAll('[data-testid="chart-value"]')[1]!.text()).toBe('—')
    await wrapper.setProps({ note: 'Current selection', fractionDigits: 0, valueSuffix: '', maximum: 200 })
    expect(wrapper.get('[data-testid="chart-caption"]').text()).toContain('Current selection')
    expect(wrapper.get('[data-testid="chart-axis"]').text()).toContain('0 — 200')
    expect(wrapper.get('[data-testid="chart-bar"]').attributes('style')).toBe('width: 6.17%;')
    await wrapper.setProps({ valueSuffix: '%', maximum: 50 })
    expect(wrapper.get('[data-testid="chart-axis"]').text()).toContain('0% — 50%')
    wrapper.unmount()
  })
})

describe('remaining requirement chart', () => {
  it('compares remaining and sole-condition counts on one scale, following the supplied ranking', async () => {
    const rows = [requirement('access_continuity', 20, 5), requirement('bus_factor', 10, 8)]
    const wrapper = mount(RequirementChart, { props: { rows, denominator: 40 } })
    expect(wrapper.get('[data-testid="chart-caption"]').text()).toContain('cohort n = 40')
    expect(wrapper.get('[data-testid="chart-axis"]').text()).toContain('0 — 20')
    expect(wrapper.get('[data-testid="chart-label"]').text()).toBe('Access continuity')
    expect(wrapper.findAll('[data-testid="chart-bar"]').map(bar => bar.attributes('style'))).toEqual(['width: 100%;', 'width: 25%;', 'width: 50%;', 'width: 40%;'])
    expect(wrapper.get('[data-testid="chart-value"]').text()).toContain('50.0% of cohort')
    await wrapper.setProps({ rows: [rows[1]!, rows[0]!] })
    expect(wrapper.get('[data-testid="chart-label"]').text()).toBe('Bus factor')
    await wrapper.setProps({ denominator: 0, rows: [requirement('empty', 0, 0)] })
    expect(wrapper.text()).not.toContain('% of cohort')
    expect(wrapper.get('[data-testid="chart-bar"]').attributes('style')).toBe('width: 0%;')
    await wrapper.setProps({ rows: [] })
    expect(wrapper.find('[data-testid="requirement-chart"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('limits the chart to the configured row count without changing the input order', () => {
    const rows = Array.from({ length: CHART_ROW_LIMIT + 2 }, (_, i) => requirement(`criterion_${i}`, i + 1, 0))
    const wrapper = mount(RequirementChart, { props: { rows, denominator: 100 } })
    expect(wrapper.findAll('[data-testid="chart-row"]')).toHaveLength(CHART_ROW_LIMIT)
    expect(wrapper.findAll('[data-testid="chart-label"]').map(label => label.text())).toEqual(rows.slice(0, CHART_ROW_LIMIT).map((_, i) => `Criterion ${i}`))
    expect(rows[0]!.criterion).toBe('criterion_0')
    wrapper.unmount()
  })
})

describe('language comparison chart', () => {
  it('normalizes every badge group against its own size on a common 0–100% scale', async () => {
    const wrapper = mount(LanguageChart, { props: { rows: [language('C', [500, 40, 2])], cohorts: cohorts(), grouping: 'highest', sort: 'gold' } })
    expect(wrapper.get('[data-testid="chart-caption"]').text()).toBe('Language share · highest badge')
    expect(wrapper.getComponent(FindingSelect).props()).toMatchObject({ modelValue: 'gold' })
    expect(wrapper.find('[data-testid="chart-axis"]').exists()).toBe(false)
    expect(wrapper.findAll('[data-testid="chart-bar"]').map(bar => bar.attributes('style'))).toEqual(['width: 50%;', 'width: 40%;', 'width: 20%;'])
    expect(wrapper.findAll('[data-testid="chart-value"]').map(value => value.text())).toEqual(['50.0%500 of 1,000 projects', '40.0%40 of 100 projects', '20.0%2 of 10 projects'])
    await wrapper.setProps({ rows: [language('Rust', [200, 30, 5])], grouping: 'cumulative', sort: 'passing' })
    expect(wrapper.get('[data-testid="chart-label"]').text()).toBe('Rust')
    expect(wrapper.get('[data-testid="chart-caption"]').text()).toBe('Language share · cumulative badges')
    expect(wrapper.getComponent(FindingSelect).props()).toMatchObject({ modelValue: 'passing' })
    expect(wrapper.findAll('[data-testid="chart-bar"]')[2]!.attributes('style')).toBe('width: 50%;')
    const empty = cohorts(); empty.gold.projects = 0
    await wrapper.setProps({ cohorts: empty, rows: [language('Rust', [200, 30, 0])] })
    expect(wrapper.findAll('[data-testid="chart-value"]')[2]!.text()).toBe('—0 of 0 projects')
    expect(wrapper.findAll('[data-testid="chart-bar"]')[2]!.attributes('style')).toBe('width: 0%;')
    await wrapper.setProps({ rows: [] })
    expect(wrapper.find('[data-testid="language-chart"]').exists()).toBe(false)
    wrapper.unmount()
  })
})

describe('mapping comparison chart', () => {
  it('uses comparable assessments as the denominator and exposes aggregate selection with native buttons', async () => {
    const rows = [mapping('large', 990, 10), mapping('small', 1, 9)]
    const wrapper = mount(MappingChart, { props: { rows } })
    const tracks = wrapper.findAll('[data-testid="mapping-chart-track"]')
    expect(tracks[0]!.findAll('[data-testid="mapping-chart-segment"]').map(span => span.attributes('style'))).toEqual(['width: 99%;', 'width: 1%;'])
    expect(tracks[1]!.findAll('[data-testid="mapping-chart-segment"]').map(span => span.attributes('style'))).toEqual(['width: 10%;', 'width: 90%;'])
    expect(wrapper.get('[data-testid="mapping-chart-row"]').text()).toContain('990 · 99.0%')
    expect(wrapper.get('[data-testid="mapping-chart-row"]').text()).toContain('10 · 1.0%')
    const button = wrapper.get('[data-testid="mapping-chart-select"]')
    expect(button.attributes('type')).toBe('button')
    expect(button.attributes('aria-label')).toBe('Compare baseline_large and target_large')
    await button.trigger('click')
    expect(wrapper.emitted('select')).toEqual([[rows[0]]])
    await wrapper.setProps({ rows: [rows[1]!] })
    expect(wrapper.get('[data-testid="mapping-chart-select"]').text()).toContain('baseline_small')
    await wrapper.setProps({ rows: [mapping('none', 0, 0)] })
    expect(wrapper.get('[data-testid="mapping-chart-row"]').text()).toContain('0 · —')
    expect(wrapper.get('[data-testid="mapping-chart-segment"]').attributes('style')).toBe('width: 0%;')
    await wrapper.setProps({ rows: [] })
    expect(wrapper.find('[data-testid="mapping-chart"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
