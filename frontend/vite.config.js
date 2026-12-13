import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Під час розробки запити /api і /ws йдуть на бекенд FastAPI (порт 8010)
// npm run build:demo (--mode demo) — статичне демо без бекенду, дані з public/data
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  define: mode === 'demo' ? { 'import.meta.env.VITE_STATIC': JSON.stringify('1') } : {},
  server: {
    port: 5180,
    proxy: {
      '/api': 'http://127.0.0.1:8010',
      '/ws': { target: 'ws://127.0.0.1:8010', ws: true },
    },
  },
}))
