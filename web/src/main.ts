import { createApp } from 'vue'
import PrimeVue from 'primevue/config'
import App from './App.vue'
import '@fontsource-variable/newsreader/standard.css'
import '@fontsource-variable/newsreader/standard-italic.css'
import '@fontsource/courier-prime/400.css'
import '@fontsource/courier-prime/700.css'
import './style.css'

// eslint-disable-next-line @typescript-eslint/no-unsafe-argument -- vue-tsc resolves this SFC import; ESLint's TS project service cannot.
createApp(App).use(PrimeVue, {
  unstyled: true,
  pt: {
    select: { overlay: { class: 'select-overlay' } },
    dialog: { mask: { class: 'overlay-mask' } },
  },
}).mount('#app')
