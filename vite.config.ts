import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'
export default defineConfig({
  root: 'web', plugins: [vue()],
  server: { proxy: { '/api': 'http://127.0.0.1:8765', '/licenses': 'http://127.0.0.1:8765' } },
  build: { outDir: 'dist', emptyOutDir: true },
  test: { server: { deps: { inline: [/element-plus\/es\/components\/.*\/style/] } }, environment: 'jsdom', include: ['src/**/*.test.ts'], restoreMocks: true,
    coverage: { provider: 'v8', include: ['src/**/*.{ts,vue}'], exclude: ['src/**/*.test.ts','src/types.ts'], reporter: ['text','html','json-summary','lcov'], thresholds: { lines: 95, statements: 95, functions: 90, branches: 90 } }
  }
})
