import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

export default defineConfig({
  base: './',
  plugins: [vue()],
  build: {
    target: 'es2020',
    rollupOptions: {
      external: ['vue', '@reff/ui'],
      output: {
        paths: { vue: 'reff://shell/shared/reff-ui.mjs', '@reff/ui': 'reff://shell/shared/reff-ui.mjs' },
        entryFileNames: 'studio.js',
        assetFileNames: '[name][extname]'
      }
    }
  }
})
