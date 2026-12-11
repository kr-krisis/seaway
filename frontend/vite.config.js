import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Під час розробки запити /api і /ws йдуть на бекенд FastAPI (порт 8010)
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5180,
    proxy: {
      '/api': 'http://127.0.0.1:8010',
      '/ws': { target: 'ws://127.0.0.1:8010', ws: true },
    },
  },
})
