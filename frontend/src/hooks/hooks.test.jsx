import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useAsync } from './useAsync';
import { useDebounce } from './useDebounce';

describe('useAsync', () => {
  it('ignores a slow response that arrives after a newer one', async () => {
    let resolveSlow;
    const slow = new Promise((resolve) => {
      resolveSlow = resolve;
    });
    const load = (page) => () => (page === 1 ? slow : Promise.resolve('page two'));
    const { result, rerender } = renderHook(({ page }) => useAsync(load(page), [page]), {
      initialProps: { page: 1 },
    });
    expect(result.current.loading).toBe(true);
    rerender({ page: 2 });
    await waitFor(() => expect(result.current.data).toBe('page two'));
    await act(async () => resolveSlow('page one'));
    expect(result.current.data).toBe('page two');
  });

  it('reports errors and can reload', async () => {
    const load = vi.fn().mockRejectedValueOnce(new Error('boom')).mockResolvedValue('fine');
    const { result } = renderHook(() => useAsync(load, []));
    await waitFor(() => expect(result.current.error?.message).toBe('boom'));
    act(() => result.current.reload());
    await waitFor(() => expect(result.current.data).toBe('fine'));
    expect(result.current.error).toBeNull();
  });
});

describe('useDebounce', () => {
  it('waits for typing to pause', () => {
    vi.useFakeTimers();
    const { result, rerender } = renderHook(({ value }) => useDebounce(value, 200), {
      initialProps: { value: 'a' },
    });
    rerender({ value: 'ab' });
    expect(result.current).toBe('a');
    act(() => vi.advanceTimersByTime(250));
    expect(result.current).toBe('ab');
    vi.useRealTimers();
  });
});
