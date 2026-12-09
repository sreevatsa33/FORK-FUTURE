import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  base: './',
  plugins: [react()],
  build: {
    outDir: '../backend/app/_forkfuture_static',
    emptyOutDir: true,
  },
})
