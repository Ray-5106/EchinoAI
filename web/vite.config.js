import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// base './' so the same build works served by the Pi and inside the Capacitor phone app
export default defineConfig({
  base: './',
  plugins: [react()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
  build: { outDir: 'dist', assetsDir: 'assets' },
})
