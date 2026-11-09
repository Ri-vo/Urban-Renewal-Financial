import { defineConfig } from 'vite';
import { fileURLToPath } from 'node:url';

// The SP2 page is a separate technical artifact; main product entry remains unchanged.
export default defineConfig({
  build: {
    rollupOptions: {
      input: {
        main: fileURLToPath(new URL('./index.html', import.meta.url)),
        sp2: fileURLToPath(new URL('./sp2.html', import.meta.url)),
      },
    },
  },
});
