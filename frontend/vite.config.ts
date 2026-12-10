import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // Single source of truth for the API location. The v0 prototype hardcoded a
    // port in one file and a different one elsewhere; here dev goes through a
    // proxy and production reads VITE_API_BASE, so the two cannot disagree.
    proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } },
  },
  build: { outDir: 'dist', sourcemap: true },
})
