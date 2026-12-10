import type { HurdleLevel, HurdleStudy } from './findings-types'

interface RequirementSeries {
  subtitle: string;
  endpoint: string;
  evidenceEndpoint: string;
  focusLevel: HurdleLevel;
  focusCriterion: string;
  focusLabel: string;
  levels: { value: HurdleLevel; label: string }[];
}

export const requirementSeries: Record<HurdleStudy, RequirementSeries> = {
  requirements: {
    subtitle: 'Part I: Metal Series', endpoint: '/api/findings', evidenceEndpoint: '/api/finding-projects',
    focusLevel: 'silver', focusCriterion: 'access_continuity', focusLabel: 'Access continuity',
    levels: [{ value: 'passing', label: 'Passing' }, { value: 'silver', label: 'Silver' }, { value: 'gold', label: 'Gold' }],
  },
  'baseline-requirements': {
    subtitle: 'Part II: Baseline Series', endpoint: '/api/baseline-findings', evidenceEndpoint: '/api/baseline-finding-projects',
    focusLevel: 'baseline-3', focusCriterion: 'osps_qa_07_01', focusLabel: 'Independent human approval',
    levels: [{ value: 'baseline-1', label: 'Baseline 1' }, { value: 'baseline-2', label: 'Baseline 2' }, { value: 'baseline-3', label: 'Baseline 3' }],
  },
}
