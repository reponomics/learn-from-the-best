<script setup lang="ts">
import './finding-layout.css'
import './research-study.css'
import { ElButton, ElInput, ElInputNumber } from 'element-plus'
import FindingSelect from './FindingSelect.vue'
import { FINDING_TABLE_LIMITS } from '../finding-display'
import { FINDING_EVIDENCE_ENABLED } from '../finding-features'
import DataProvenance from './DataProvenance.vue'
import AnimatedDisclosure from './AnimatedDisclosure.vue'
import { computed, nextTick, ref } from 'vue'
import AssessmentLink from './AssessmentLink.vue'
import { useCouplingFindings } from '../coupling-findings'
import type { CouplingFilter, CouplingPair } from '../coupling-findings-types'
import CouplingPlot from './CouplingPlot.vue'
import CouplingDetail from './CouplingDetail.vue'
const state = useCouplingFindings()
const { selection, result, busy, error, selected, detail, detailBusy, detailError, filter, projects, evidenceBusy, evidenceError, total, hasMore, exportBusy, exportError } = state
const showAll = ref(false), detailElement = ref<HTMLElement>()
const criteria = computed(() => new Map(result.value?.criteria.map(item => [item.id, item])))
const label = (id: string) => criteria.value.get(id)?.label || id
const rows = computed(() => showAll.value ? result.value?.pairs || [] : (result.value?.pairs || []).slice(0, FINDING_TABLE_LIMITS.coupling))
let trigger: HTMLElement | SVGElement | null = null
async function inspect(pair: CouplingPair) {
  trigger = document.activeElement as HTMLElement
  state.openPair(pair); await nextTick(); detailElement.value?.focus()
}
async function close() { state.closePair(); await nextTick(); trigger?.focus() }
function outcome(value: string) { state.filterEvidence({ outcome: value as CouplingFilter['outcome'] }) }
</script>

<template>
  <div class="research-study coupling-findings">
    <header class="study-introduction finding-introduction">
      <div>
        <h2>Which criteria move together?</h2>
        <p>Explore associations between recorded Met and Unmet answers, within and across badge levels.</p>
      </div>
      <DataProvenance v-if="result" :timing="result.snapshot" />
    </header>
    <div class="research-controls">
      <label>
        Assessment population
        <FindingSelect
          v-model="selection.population"
          class="coupling-population"
          data-testid="coupling-population"
          id="coupling-population"
          label="Assessment population"
          :options="[
            { value: 'all', label: 'All assessments' },
            { value: 'badge', label: 'At least Passing' },
            { value: 'in-progress', label: 'Below Passing' },
          ]"
        />
      </label>
      <label>
        Criterion track
        <FindingSelect
          v-model="selection.track"
          class="coupling-track"
          data-testid="coupling-track"
          id="coupling-track"
          label="Criterion track"
          :options="[
            { value: 'all', label: 'All tracks' },
            { value: 'metal', label: 'Metal only' },
            { value: 'baseline', label: 'Baseline only' },
          ]"
        />
      </label>
      <label>
        Pair relationship
        <FindingSelect
          v-model="selection.scope"
          class="coupling-scope"
          data-testid="coupling-scope"
          id="coupling-scope"
          label="Pair relationship"
          :options="[
            { value: 'all', label: 'All pairs' },
            { value: 'within-level', label: 'Share a badge level' },
            { value: 'cross-level', label: 'Different levels, same track' },
            { value: 'cross-track', label: 'Baseline ↔ Metal' },
          ]"
        />
      </label>
      <label>
        Cross-references in explanations
        <FindingSelect
          v-model="selection.reuse"
          class="coupling-reuse"
          data-testid="coupling-reuse"
          aria-describedby="coupling-reference-help"
          id="coupling-reuse"
          label="Cross-references in explanations"
          :options="[
            { value: 'all', label: 'Include all' },
            { value: 'unmarked', label: 'Exclude cross-references' },
          ]"
        />
      </label>
      <label>
        Minimum comparable assessments
        <ElInputNumber
          :model-value="selection.min_n"
          @change="selection.min_n = $event ?? 1"
          :min="1"
          :max="result?.population.all"
          :step="1"
          step-strictly
          controls-position="right"
          aria-label="Minimum comparable assessments"
          class="coupling-min-n"
          data-testid="coupling-min-n"
        />
      </label>
      <label>
        Minimum of each answer state
        <ElInputNumber
          :model-value="selection.min_state"
          @change="selection.min_state = $event ?? 1"
          :min="1"
          :max="result?.population.all"
          :step="1"
          step-strictly
          controls-position="right"
          aria-label="Minimum of each answer state"
          class="coupling-min-state"
          data-testid="coupling-min-state"
        />
      </label>
      <label>
        Rank by
        <FindingSelect
          v-model="selection.sort"
          class="coupling-sort"
          data-testid="coupling-sort"
          id="coupling-sort"
          label="Rank by"
          :options="[
            { value: 'phi', label: 'Same answers (φ)' },
            { value: 'inverse', label: 'Opposite answers (φ)' },
            { value: 'agreement', label: 'Raw agreement' },
            { value: 'support', label: 'Comparable assessments' },
          ]"
        />
      </label>
      <label>
        Find a criterion
        <ElInput
          aria-label="Find a criterion"
          v-model.lazy="selection.q"
          type="search"
          placeholder="e.g. testing or crypto"
          class="coupling-query"
          data-testid="coupling-query"
        />
      </label>
    </div>
    <p id="coupling-reference-help" class="research-note">
      “Exclude cross-references” omits assessments where either explanation cites the other criterion’s ID or alias in
      square brackets, such as <code>[bus_factor]</code>.
    </p>
    <p class="research-note">
      The minimum state count applies separately to Met and Unmet for each criterion among comparable assessments. These
      adjustable cutoffs avoid ranking a pair from only a handful of less-common answers.
    </p>
    <p v-if="busy" role="status">Reading the coupling analysis…</p>
    <div v-if="error" class="message" role="alert">
      {{ error }}
      <ElButton data-testid="coupling-retry" native-type="button" @click="state.loadSummary">Retry coupling analysis</ElButton>
    </div>
    <template v-if="result">
      <div class="research-summary">
        <p>
          <strong>{{ result.eligible_pairs.toLocaleString() }} eligible criterion pairs</strong> across
          {{ result.population.selected.toLocaleString() }} assessments.
        </p>
        <ElButton
          data-testid="coupling-export"
          native-type="button"
          :disabled="exportBusy || !result.eligible_pairs"
          @click="state.exportCsv">{{ exportBusy ? 'Preparing export…' : 'Download full ranking' }}</ElButton>
      </div>
      <div v-if="exportError" role="alert">
        {{ exportError }}
        <ElButton data-testid="coupling-export-retry" native-type="button" @click="state.exportCsv">Retry export</ElButton>
      </div>
      <p class="research-note">
        φ (phi) measures how strongly Met and Unmet answers vary together: +1 means they always match, −1 means they
        always differ, and 0 means no association. N/A and unanswered statuses are excluded from this ranking.
      </p>
      <CouplingPlot
        v-if="result.pairs.length"
        :pairs="result.pairs"
        :selected="selected?.id"
        :label="label"
        @select="inspect"
      />
      <p v-if="rows.length" class="table-scroll-hint">Scroll the table to see all columns →</p>
      <div v-if="rows.length" class="study-table-scroll" tabindex="0" role="region" aria-label="Criterion pair comparisons"><table class="research-table coupling-table" data-testid="coupling-table">
        <caption>
          {{
            result.pairs.length.toLocaleString()
          }}
          pairs returned; showing
          {{
            rows.length
          }}. The export includes all
          {{
            result.eligible_pairs.toLocaleString()
          }}
          eligible pairs. Select a pair to inspect its criteria and answer combinations.
        </caption>
        <thead>
          <tr>
            <th scope="col">Criterion pair</th>
            <th scope="col" aria-label="Association coefficient (phi)">φ (phi)</th>
            <th scope="col">Agree</th>
            <th scope="col">Compared</th>
          </tr>
        </thead>
        <tbody>
          <tr
            data-testid="coupling-row"
            v-for="pair in rows"
            :key="pair.id"
            :class="{ selected: pair.id === selected?.id }"
          >
            <th scope="row">
              <ElButton
                link
                native-type="button"
                class="coupling-pair"
                data-testid="coupling-pair"
                :aria-label="`Inspect ${label(pair.a)} and ${label(pair.b)}`"
                @click="inspect(pair)"><span class="pair-label">{{ label(pair.a) }}</span><span class="pair-label">↔ {{ label(pair.b) }}</span></ElButton><span class="muted-line">{{ criteria.get(pair.a)?.levels.join(', ') }} ↔ {{ criteria.get(pair.b)?.levels.join(', ') }}</span>
            </th>
            <td>{{ pair.phi?.toFixed(3) ?? '—' }}</td>
            <td>{{ pair.agreement_percent?.toFixed(1) ?? '—' }}%</td>
            <td>{{ pair.n.toLocaleString() }}</td>
          </tr>
        </tbody>
      </table></div>
      <div v-if="result.pairs.length > FINDING_TABLE_LIMITS.coupling" class="research-more">
        <ElButton data-testid="coupling-show-all" native-type="button" @click="showAll = !showAll">{{
          showAll ? `Show first ${FINDING_TABLE_LIMITS.coupling}` : `Show all ${result.pairs.length} returned pairs`
        }}</ElButton>
      </div>
      <p v-if="!rows.length" class="coupling-empty">
        No criterion pairs meet these filters. Try reducing the minimum counts or widening the pair relationship.
      </p>
    </template>
    <section
      v-if="selected"
      ref="detailElement"
      class="research-detail"
      data-testid="research-detail"
      tabindex="-1"
      aria-labelledby="coupling-detail-heading"
    >
      <header class="detail-heading">
        <h3 id="coupling-detail-heading">{{ label(selected.a) }} ↔ {{ label(selected.b) }}</h3>
        <ElButton native-type="button" class="close-coupling" data-testid="close-coupling" @click="close">Close comparison</ElButton>
      </header>
      <p v-if="detailBusy" role="status">Opening the comparison…</p>
      <div v-if="detailError" role="alert">
        {{ detailError }}
        <ElButton data-testid="coupling-detail-retry" native-type="button" @click="state.loadDetail">Retry comparison</ElButton>
      </div>
      <CouplingDetail v-if="detail" :detail="detail" @inspect="state.filterEvidence" />
      <section
        v-if="FINDING_EVIDENCE_ENABLED"
        class="research-evidence coupling-evidence"
        data-testid="coupling-evidence"
        aria-labelledby="coupling-evidence-heading"
        :aria-busy="evidenceBusy"
      >
        <div class="evidence-controls">
          <h4 id="coupling-evidence-heading">Assessment evidence</h4>
          <label>
            Inspect
            <FindingSelect
              data-testid="coupling-evidence-filter"
              :model-value="filter.outcome"
              @update:model-value="outcome"
              id="coupling-evidence-filter"
              label="Inspect"
              :options="[
                { value: 'all', label: 'All answer combinations' },
                { value: 'agree', label: 'Binary agreements' },
                { value: 'disagree', label: 'Binary disagreements' },
              ]"
            />
          </label>
        </div>
        <p v-if="filter.a_status" class="matrix-filter" data-testid="matrix-filter">
          Selected cell: A {{ filter.a_status }} / B {{ filter.b_status }}.
          <ElButton
            data-testid="coupling-clear-cell"
            native-type="button"
            @click="state.filterEvidence({ outcome: 'all' })">Clear cell filter</ElButton>
        </p>
        <p v-if="evidenceBusy && !projects.length" role="status">Opening the assessments…</p>
        <div v-if="evidenceError" role="alert">
          {{ evidenceError }}
          <ElButton data-testid="coupling-evidence-retry" native-type="button" @click="state.retryEvidence">Retry evidence</ElButton>
        </div>
        <p v-if="!evidenceBusy && !evidenceError" role="status">
          {{ total.toLocaleString() }} assessments; showing {{ projects.length.toLocaleString() }}
        </p>
        <ol class="research-evidence-list" data-testid="research-evidence-list">
          <li data-testid="coupling-evidence-entry" v-for="project in projects" :key="project.id">
            <header>
              <h5>
                <AssessmentLink :project-id="project.id">{{ project.name || `Project ${project.id}` }}</AssessmentLink>
              </h5>
              <span class="project-reference">No. {{ project.id }}</span>
            </header>
            <div class="answer-comparison" data-testid="answer-comparison">
              <section v-for="side in ['a', 'b'] as const" :key="side">
                <h6>
                  {{ side.toUpperCase() }} · {{ label(selected[side]) }} ·
                  {{ project[side].status === '?' ? 'Unanswered' : project[side].status }}
                </h6>
                <p class="answer-text" data-testid="answer-text">
                  {{ project[side].text || 'No explanation recorded.' }}
                </p>
                <AssessmentLink
                  :project-id="project.id"
                  :criterion="selected[side]"
                  :level="criteria.get(selected[side])?.levels[0]">View response ↗</AssessmentLink>
              </section>
            </div>
            <p v-if="project.project_entry_attribution" class="research-note">
              {{ project.project_entry_attribution }} · {{ project.project_entry_license }}
            </p>
          </li>
        </ol>
        <div v-if="hasMore" class="research-more">
          <ElButton
            data-testid="coupling-evidence-more"
            native-type="button"
            :disabled="evidenceBusy"
            @click="state.more">{{ evidenceBusy ? 'Loading assessments…' : 'Load more assessments' }}</ElButton>
        </div>
      </section>
    </section>
    <AnimatedDisclosure class="research-method" label="How to read this analysis"><p>
        Each distinct criterion ID appears once, even if used at multiple levels. Badge-achievement prerequisites are
        excluded. Rankings use Pearson’s binary association coefficient (φ), with a separate minimum for each
        criterion’s Met and Unmet counts. Shared-level pairs overlap at least one level; different-level pairs have no
        shared level within one track. Cross-track pairs compare Baseline with Metal.
      </p>
      <p>
        Associations compare Met and Unmet answer statuses. Missing and N/A answers remain visible in the full matrix.
      </p>
      <p>The adjustable support thresholds are exploratory choices, not significance tests.</p></AnimatedDisclosure>
  </div>
</template>
