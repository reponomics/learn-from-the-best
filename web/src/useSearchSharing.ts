import { computed, onScopeDispose, ref, type Ref } from 'vue'
import { readSharedSearch, sharedSearchHash } from './search-sharing'
import type { Selection } from './types'

export function useSearchSharing(selection: Ref<Selection>, restore: (value: Selection) => void) {
  const importError = ref('')
  let timer: ReturnType<typeof setTimeout> | undefined
  const encoded = computed(() => {
    try { return { hash: sharedSearchHash(selection.value), error: '' } }
    catch (error) { return { hash: '', error: (error as Error).message } }
  })
  const hash = computed(() => importError.value ? '' : encoded.value.hash)
  const problem = computed(() => encoded.value.error)
  const link = computed(() => hash.value ? `${window.location.origin}${window.location.pathname}${hash.value}` : '')

  function cancel() { clearTimeout(timer) }
  function restoreLocation(): boolean {
    cancel()
    try {
      const value = readSharedSearch(window.location.hash)
      importError.value = ''
      if (!value) return false
      if (sharedSearchHash(value) !== hash.value) restore(value)
    } catch (error) {
      importError.value = (error as Error).message
    }
    return true
  }
  function replace() {
    cancel()
    if (hash.value && window.location.hash !== hash.value) window.history.replaceState(null, '', hash.value)
  }
  function schedule() {
    cancel()
    if (hash.value) timer = setTimeout(replace, 150)
  }
  onScopeDispose(cancel)
  return { importError, hash, problem, link, restoreLocation, replace, schedule, cancel }
}
