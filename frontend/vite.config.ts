import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// Override the ports when 5173/8000 are taken: TASKFORGE_UI_PORT, TASKFORGE_API_PORT (see scripts/dev.sh).
declare const process: { env: Record<string, string | undefined> }; // no @types/node in this project
const uiPort = Number(process.env.TASKFORGE_UI_PORT ?? 5173);
const apiPort = Number(process.env.TASKFORGE_API_PORT ?? 8000);

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': '/src' } },
  server: {
    port: uiPort,
    strictPort: true,
    proxy: { '/api': { target: `http://127.0.0.1:${apiPort}`, changeOrigin: true } },
  },
});
