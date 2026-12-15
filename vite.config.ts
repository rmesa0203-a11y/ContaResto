import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// https://vitejs.dev/config/
export default defineConfig({
  base: './',
  plugins: [react({ exclude: [/assets\//, /node_modules/] })],
  optimizeDeps: {
    noDiscovery: true,
    include: [],
    entries: [],
  },
  build: {
    outDir: 'dist',
    target: 'es2020',
    assetsDir: 'assets',
    chunkSizeWarningLimit: 2000,
  },
  server: {
    host: '0.0.0.0',
    port: 3000,
    hmr: false,
    ws: false,
    preTransformRequests: false,
    warmup: {
      clientFiles: [],
      ssrFiles: [],
    },
    watch: {
      ignored: [
        '**/assets/**',
        '**/dist/**',
        '**/public/**',
        '**/bin/**',
        '**/*.apk',
        '**/*.py',
        '**/node_modules/**',
        '**/.git/**',
      ],
    },
  },
});
