import { defineConfig } from 'vite';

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
  base: './',
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy },
  preview: { host: '127.0.0.1', port: 5174, strictPort: true, proxy },
});
