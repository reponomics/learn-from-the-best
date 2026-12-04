import js from '@eslint/js'
import { globalIgnores } from 'eslint/config'
import vue from 'eslint-plugin-vue'
import { withVueTs, vueTsConfigs } from '@vue/eslint-config-typescript'
import globals from 'globals'
import tseslint from 'typescript-eslint'

export default withVueTs(
  { rootDir: import.meta.dirname, allowComponentTypeUnsafety: false },
  globalIgnores(['node_modules/**', 'web/dist/**', 'web/coverage/**', 'data/**', 'venv/**']),
  {
    files: ['eslint.config.js'],
    ...js.configs.recommended,
    languageOptions: { globals: globals.node },
  },
  { files: ['web/src/**/*.{ts,vue}', 'vite.config.ts'] },
  js.configs.recommended,
  vue.configs['flat/essential'],
  vueTsConfigs.recommendedTypeChecked,
  { languageOptions: { globals: globals.browser } },
  {
    files: ['web/src/**/*.test.ts'],
    // vue-tsc checks test types. Syntax lint avoids false positives from mocked
    // browser APIs and the deliberately generic VueWrapper test helpers.
    ...tseslint.configs.disableTypeChecked,
  },
)
