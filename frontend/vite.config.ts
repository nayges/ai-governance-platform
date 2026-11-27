import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// The dev server proxies /api to the FastAPI backend (override with API_PROXY_TARGET).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    rollupOptions: {
      output: { manualChunks: { recharts: ['recharts'], react: ['react', 'react-dom', 'react-router-dom'] } },
    },
  },
  server: {
    port: 5330,
    proxy: {
      '/api': { target: process.env.API_PROXY_TARGET ?? 'http://localhost:8230', changeOrigin: true },
    },
  },
  preview: {
    port: 4330,
    proxy: {
      '/api': { target: process.env.API_PROXY_TARGET ?? 'http://localhost:8230', changeOrigin: true },
    },
  },
})
