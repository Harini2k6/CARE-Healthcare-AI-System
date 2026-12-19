import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The CARE FastAPI backend runs on http://127.0.0.1:8000 (see backend/app/main.py).
// /api requests from the dev server are proxied there, so the front end can call
// relative URLs such as /api/predict. /openapi.json is proxied the same way.
const API_TARGET = process.env.CARE_API_URL || 'http://127.0.0.1:8000';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: API_TARGET, changeOrigin: true },
      // Field definitions for the 73-input prediction form come from the backend's OpenAPI schema.
      '/openapi.json': { target: API_TARGET, changeOrigin: true },
    },
  },
  build: {
    outDir: 'dist',
    // The 3D mascot pulls in three.js; keep it out of the main bundle.
    rollupOptions: {
      output: {
        manualChunks: { three: ['three'] },
      },
    },
  },
});
