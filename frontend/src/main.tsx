import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';

function App() {
  const [status, setStatus] = useState('연결 확인 중');
  useEffect(() => {
    const controller = new AbortController();
    async function check() {
      try {
        const reply = await fetch('/health', { cache: 'no-store', signal: controller.signal });
        const health = await reply.json();
        if (!reply.ok || health?.status !== 'ok' || health.production !== false) throw Error();
        setStatus('오프라인 검토 API 연결됨');
      } catch {
        if (!controller.signal.aborted) setStatus('오프라인 검토 API 연결 실패');
      }
    }
    void check();
    return () => controller.abort();
  }, []);
  return (
    <main>
      <h1>정비사업 검토 · RT1</h1>
      <p role="status">{status}</p>
    </main>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
