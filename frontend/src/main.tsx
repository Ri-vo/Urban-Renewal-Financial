import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { createApiClient, LatestRequest } from './api';
import { reviewState } from './browser-state';

const api = createApiClient();

function App() {
  const [status, setStatus] = useState('연결 확인 중');
  useEffect(() => {
    const request = new LatestRequest();
    void request.run(async signal => {
      await api.health(signal);
      const view = await api.example('synthetic', signal);
      return reviewState.claim({ view })?.legal_rule_active === false;
    }, outcome => {
      setStatus('value' in outcome && outcome.value
        ? '오프라인 검토 API 연결됨 · 예시 법규 Rule OFF'
        : '오프라인 검토 API 연결 실패');
    });
    return () => request.invalidate();
  }, []);
  return (
    <main>
      <h1>정비사업 검토 · RT1</h1>
      <p role="status">{status}</p>
    </main>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
