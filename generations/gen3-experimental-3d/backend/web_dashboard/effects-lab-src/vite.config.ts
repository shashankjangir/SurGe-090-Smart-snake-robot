import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import path from 'node:path';

export default defineConfig({
  base: '/static/effects-lab/',
  plugins: [react(), tailwindcss()],
  build: {
    outDir: path.resolve(__dirname, '../static/effects-lab'),
    emptyOutDir: true,
  },
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
      framer: path.resolve(__dirname, './src/shims/framer.ts'),
    },
  },
});
