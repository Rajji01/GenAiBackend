import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Dev proxy = the frontend's API gateway stand-in. The browser talks ONLY
// to :5173; Vite forwards each /api/<service> prefix to that service's
// port and strips the prefix. This is why NO service needs a CORS config
// for local dev — same-origin as far as the browser can tell. (Vite 4
// pinned: this machine runs Node 16; Vite 5 wants Node 18+.)
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api/inventory': {
        target: 'http://localhost:8081',
        changeOrigin: true,
        rewrite: p => p.replace(/^\/api\/inventory/, ''),
      },
      '/api/booking': {
        target: 'http://localhost:8082',
        changeOrigin: true,
        rewrite: p => p.replace(/^\/api\/booking/, ''),
      },
      '/api/payment': {
        target: 'http://localhost:8083',
        changeOrigin: true,
        rewrite: p => p.replace(/^\/api\/payment/, ''),
      },
      '/api/notification': {
        target: 'http://localhost:8084',
        changeOrigin: true,
        rewrite: p => p.replace(/^\/api\/notification/, ''),
      },
    },
  },
})
