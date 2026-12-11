import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// In development the dashboard calls /api/... on its own origin and Vite forwards it
// to the FastAPI backend, so no CORS setup is needed. Point it elsewhere with
// PR_SENTINEL_API=http://host:port in frontend/.env.local
export default defineConfig(({ mode }) => {
  const backend = loadEnv(mode, '.', '').PR_SENTINEL_API || 'http://127.0.0.1:8000'

  return {
    plugins: [react(), tailwindcss()],
    server: {
      proxy: {
        // A 14B review of a large PR can take a few minutes.
        '/api': { target: backend, changeOrigin: true, timeout: 600000, proxyTimeout: 600000 },
        '/health': { target: backend, changeOrigin: true },
      },
    },
  }
})
