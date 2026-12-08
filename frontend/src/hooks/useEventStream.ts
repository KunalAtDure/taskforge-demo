import { useEffect, useRef, useState } from 'react';
import type { FactoryEvent } from '@/services/types';

/** Live factory events over Server-Sent Events. Calls onEvent for each one; reconnects automatically. */
export function useEventStream(onEvent: (e: FactoryEvent) => void, runId?: number | null) {
  const [connected, setConnected] = useState(false);
  const handler = useRef(onEvent);
  handler.current = onEvent;

  useEffect(() => {
    const url = runId ? `/api/stream?run_id=${runId}` : '/api/stream';
    const source = new EventSource(url);
    source.onopen = () => setConnected(true);
    source.onerror = () => setConnected(false);
    source.addEventListener('factory', (msg) => {
      try {
        handler.current(JSON.parse((msg as MessageEvent).data));
      } catch {
        /* ignore malformed */
      }
    });
    return () => source.close();
  }, [runId]);

  return connected;
}
