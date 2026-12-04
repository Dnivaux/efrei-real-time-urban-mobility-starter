import { useEffect, useRef, useState } from 'react';

export interface ApiState<T> {
  data: T | undefined;
  error: string | null;
  loading: boolean;
}

/**
 * Charge une ressource et la recharge quand `key` change.
 * Les données précédentes restent affichées pendant le rechargement (pas de clignotement)
 * et les requêtes obsolètes sont annulées.
 */
export function useApiData<T>(
  fetcher: ((signal: AbortSignal) => Promise<T>) | null,
  key: string,
): ApiState<T> {
  const [state, setState] = useState<ApiState<T>>({ data: undefined, error: null, loading: !!fetcher });
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  useEffect(() => {
    const current = fetcherRef.current;
    if (!current) {
      setState({ data: undefined, error: null, loading: false });
      return;
    }
    const controller = new AbortController();
    setState((s) => ({ ...s, loading: true }));
    current(controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setState({ data, error: null, loading: false });
      })
      .catch((error: Error) => {
        if (controller.signal.aborted || error.name === 'AbortError') return;
        setState((s) => ({ data: s.data, error: error.message, loading: false }));
      });
    return () => controller.abort();
  }, [key]);

  return state;
}
