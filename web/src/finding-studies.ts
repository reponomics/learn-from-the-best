import type { FindingStudy } from './findings-types'

export const findingStudies: { id: FindingStudy; title: string; description: string }[] = [
  { id: 'requirements', title: 'Remaining badge requirements', description: 'Compare the requirements still unsatisfied by projects close to their next Metal badge.' },
  { id: 'languages', title: 'Languages across badge levels', description: 'Explore the languages recorded by Gold projects and compare their rankings across Metal badge levels.' },
  { id: 'mappings', title: 'Baseline-to-Metal mappings', description: 'Compare recorded answers with the statuses proposed by upstream’s Baseline-to-Metal mapping.' },
  { id: 'coupling', title: 'Criterion coupling', description: 'Explore associations between recorded Met and Unmet answers, within and across badge levels.' },
  { id: 'mentions', title: 'Project mentions', description: 'References from other project assessments to projects holding at least a Passing badge.' },
  { id: 'missing-urls', title: 'Incompleteness and URLs', description: 'Met answers with qualifying explanations that lack required URLs.' },
]
