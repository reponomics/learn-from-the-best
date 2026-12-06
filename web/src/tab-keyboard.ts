const navigationKeys = new Set(['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End'])

/** Keep tab navigation from scrolling the page and add first/last-tab shortcuts. */
export function handleTabNavigation(event: KeyboardEvent) {
  const target = event.target
  if (!navigationKeys.has(event.key) || !(target instanceof HTMLElement) || target.getAttribute('role') !== 'tab') return
  event.preventDefault()
  // Element Plus owns arrow navigation; supplement only the missing shortcuts.
  if (event.key !== 'Home' && event.key !== 'End') return
  const tabs = target.closest('[role="tablist"]')!.querySelectorAll<HTMLElement>('[role="tab"]:not(.is-disabled)')
  const next = event.key === 'Home' ? tabs[0] : tabs[tabs.length - 1]
  event.stopPropagation()
  next.focus()
  next.click()
}
