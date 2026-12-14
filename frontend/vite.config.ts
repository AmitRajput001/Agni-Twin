import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Dev server forwards /api to the Python backend.
const backend = process.env.BACKEND_URL || 'http://localhost:8000'

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { '/api': backend, '/docs': backend, '/openapi.json': backend } },
  build: {
    rollupOptions: { output: { manualChunks: { react: ['react', 'react-dom', 'react-router-dom'], charts: ['recharts'] } } },
  },
})
