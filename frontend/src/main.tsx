import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { createApiClient, LatestRequest } from './api';

const api = createApiClient();

function App() {
  const [status, setStatus] = useState('연결 확인 중');
  useEffect(() => {
    const request = new LatestRequest();
    void request.run(api.health, outcome => {
      setStatus('value' in outcome ? '오프라인 검토 API 연결됨' : '오프라인 검토 API 연결 실패');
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
