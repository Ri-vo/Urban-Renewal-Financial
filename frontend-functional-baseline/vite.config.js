import { readFileSync } from 'node:fs';
import { defineConfig } from 'vite';
import { fileURLToPath } from 'node:url';

function licenseBanner(...paths) {
  return paths.map(path => {
    const license = readFileSync(new URL(`./node_modules/${path}`, import.meta.url), 'utf8');
    return `/*!\n${license.replaceAll('*/', '* /')}\n*/`;
  }).join('\n');
}

const target = 'http://127.0.0.1:8767';
const proxy = Object.fromEntries(['/api', '/health'].map(path => [
  path,
  {
    target,
    changeOrigin: true,
    configure(server) {
      // The loopback API checks Origin on writes. Vite forwards to the same trusted provider.
      server.on('proxyReq', (request, incoming) => {
        const origin = incoming.headers.origin;
        if (origin && origin === `http://${incoming.headers.host}`) {
          request.setHeader('Origin', target);
        }
      });
    },
  },
]));

export default defineConfig({
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy },
  preview: { host: '127.0.0.1', port: 5174, strictPort: true, proxy },
  build: {
    rollupOptions: {
      input: {
        main: fileURLToPath(new URL('./index.html', import.meta.url)),
        sp2: fileURLToPath(new URL('./sp2.html', import.meta.url)),
        'site-comparison': fileURLToPath(new URL('./site-comparison.html', import.meta.url)),
        'workspace-pipeline': fileURLToPath(new URL('./workspace-pipeline.html', import.meta.url)),
        'evidence-reader': fileURLToPath(new URL('./evidence-reader.html', import.meta.url)),
        'atlas-screening': fileURLToPath(new URL('./atlas-screening.html', import.meta.url)),
        'evidence-and-claims': fileURLToPath(new URL('./evidence-and-claims.html', import.meta.url)),
        'redevelopment-review': fileURLToPath(new URL('./redevelopment-review.html', import.meta.url)),
        'spatial-studio': fileURLToPath(new URL('./spatial-studio.html', import.meta.url)),
      },
      output: {
        banner(chunk) {
          if (chunk.name === 'maplibre-gl') return licenseBanner('maplibre-gl/LICENSE.txt');
          if (chunk.name === 'atlas-map') return licenseBanner('react-map-gl/LICENSE');
          return '';
        },
      },
    },
  },
  worker: { rollupOptions: { output: { banner: () => licenseBanner('maplibre-gl/LICENSE.txt') } } },
});


