import { computed, ref, shallowRef } from 'vue'

export type SortDirection = 'ascending' | 'descending'

export function useTableSort<T extends string>(initial: T) {
  const sort = shallowRef<T>(initial)
  const direction = ref<SortDirection>('descending')
  const sortArrow = computed(() => direction.value === 'descending' ? '↓' : '↑')
  function nextDirection(column: T): SortDirection {
    return sort.value === column && direction.value === 'descending' ? 'ascending' : 'descending'
  }
  function toggleSort(column: T) {
    direction.value = nextDirection(column)
    sort.value = column
  }
  function ariaSort(column: T) { return sort.value === column ? direction.value : 'none' }
  function sortAction(column: T, label: string) { return `Sort by ${label}, ${nextDirection(column)}` }
  return { sort, direction, sortArrow, toggleSort, ariaSort, sortAction }
}
