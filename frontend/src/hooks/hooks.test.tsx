import { act, renderHook, waitFor } from '@testing-library/react';
import { useApiData } from './useApiData';
import { useClock } from './useClock';
import { useDebounced } from './useDebounced';
import { useTheme } from './useTheme';

describe('useApiData', () => {
  it('loads data and keeps it on reload errors', async () => {
    let fail = false;
    const fetcher = vi.fn(async () => {
      if (fail) throw new Error('down');
      return 42;
    });
    const { result, rerender } = renderHook(({ k }) => useApiData(fetcher, k), { initialProps: { k: 'a' } });
    await waitFor(() => expect(result.current.data).toBe(42));
    fail = true;
    rerender({ k: 'b' });
    await waitFor(() => expect(result.current.error).toBe('down'));
    expect(result.current.data).toBe(42);
  });

  it('is idle without fetcher and ignores aborted requests', async () => {
    const { result } = renderHook(() => useApiData(null, 'x'));
    expect(result.current).toEqual({ data: undefined, error: null, loading: false });

    const aborting = vi.fn(async () => {
      throw new DOMException('aborted', 'AbortError');
    });
    const { result: r2 } = renderHook(() => useApiData(aborting, 'y'));
    await waitFor(() => expect(aborting).toHaveBeenCalled());
    expect(r2.current.error).toBeNull();
  });
});

describe('useTheme', () => {
  it('toggles and persists the theme', () => {
    window.localStorage.setItem('paname-mobility-theme', 'light');
    const { result } = renderHook(() => useTheme());
    expect(result.current[0]).toBe('light');
    act(() => result.current[1]());
    expect(result.current[0]).toBe('dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(window.localStorage.getItem('paname-mobility-theme')).toBe('dark');
  });

  it('defaults to the dark theme', () => {
    window.localStorage.clear();
    const { result } = renderHook(() => useTheme());
    expect(result.current[0]).toBe('dark');
  });
});

describe('timers', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('useDebounced delays updates', () => {
    const { result, rerender } = renderHook(({ v }) => useDebounced(v, 200), { initialProps: { v: 1 } });
    rerender({ v: 2 });
    expect(result.current).toBe(1);
    act(() => vi.advanceTimersByTime(250));
    expect(result.current).toBe(2);
  });

  it('useClock ticks', () => {
    const { result } = renderHook(() => useClock(1000));
    const first = result.current.getTime();
    act(() => vi.advanceTimersByTime(2000));
    expect(result.current.getTime()).toBeGreaterThan(first);
  });
});
