import type { AnalysisTiming } from './provenance'

export interface StudySnapshot extends AnalysisTiming { sha256: string; generation?: string }
export const studyReplacedMessage = 'These results have been replaced. Reload the page to view the current analysis.'

export function pinStudy(params: URLSearchParams, snapshot: StudySnapshot | undefined) {
  if (snapshot?.generation) params.set('generation', snapshot.generation)
}

export function checkStudySnapshot(expected: StudySnapshot, actual: StudySnapshot | undefined) {
  if (!actual) return
  if (expected.sha256 !== actual.sha256 || expected.generation !== actual.generation) {
    throw new Error(studyReplacedMessage)
  }
}
