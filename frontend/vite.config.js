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
        d8: fileURLToPath(new URL('./d8.html', import.meta.url)),
        d7: fileURLToPath(new URL('./d7.html', import.meta.url)),
        d6: fileURLToPath(new URL('./d6.html', import.meta.url)),
        d4: fileURLToPath(new URL('./d4.html', import.meta.url)),
        d13: fileURLToPath(new URL('./d13.html', import.meta.url)),
        d11: fileURLToPath(new URL('./d11.html', import.meta.url)),
        d10: fileURLToPath(new URL('./d10.html', import.meta.url)),
      },
      output: {
        banner(chunk) {
          if (chunk.name === 'SampleViewer') return licenseBanner('three/LICENSE');
          if (chunk.name === 'maplibre-gl') return licenseBanner('maplibre-gl/LICENSE.txt');
          if (chunk.name === 'atlas-map') return licenseBanner('react-map-gl/LICENSE');
          return '';
        },
      },
    },
  },
  worker: { rollupOptions: { output: { banner: () => licenseBanner('maplibre-gl/LICENSE.txt') } } },
});


