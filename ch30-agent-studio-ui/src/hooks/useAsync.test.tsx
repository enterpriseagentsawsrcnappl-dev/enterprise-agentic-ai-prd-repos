import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useState } from 'react';
import { useAsync, usePolling } from './useAsync';
import { ApiError } from '../api/client';

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function Loader({ loader, deps = ['a'] }: { loader: () => Promise<string>; deps?: string[] }) {
  const state = useAsync(loader, deps);
  return (
    <div>
      <p data-testid="loading">{state.loading ? 'loading' : 'idle'}</p>
      <p data-testid="data">{state.data ?? 'none'}</p>
      <p data-testid="forbidden">{state.forbidden ? 'forbidden' : 'allowed'}</p>
      <p data-testid="error">{state.error instanceof Error ? state.error.message : 'no-error'}</p>
      <button onClick={state.reload}>reload</button>
    </div>
  );
}

describe('useAsync', () => {
  it('starts loading, then exposes the resolved data', async () => {
    render(<Loader loader={() => Promise.resolve('hello')} />);
    expect(screen.getByTestId('loading').textContent).toBe('loading');
    await waitFor(() => expect(screen.getByTestId('data').textContent).toBe('hello'));
    expect(screen.getByTestId('loading').textContent).toBe('idle');
    expect(screen.getByTestId('error').textContent).toBe('no-error');
  });

  it('exposes an error and flags 403 responses as forbidden', async () => {
    const err = new ApiError(403, { code: 'forbidden', message: 'Nope' });
    render(<Loader loader={() => Promise.reject(err)} />);
    await waitFor(() => expect(screen.getByTestId('forbidden').textContent).toBe('forbidden'));
    expect(screen.getByTestId('error').textContent).toBe('Nope');
    expect(screen.getByTestId('loading').textContent).toBe('idle');
  });

  it('keeps other errors without marking them forbidden', async () => {
    render(<Loader loader={() => Promise.reject(new Error('down'))} />);
    await waitFor(() => expect(screen.getByTestId('error').textContent).toBe('down'));
    expect(screen.getByTestId('forbidden').textContent).toBe('allowed');
  });

  it('reloads when reload is called', async () => {
    const loader = vi.fn().mockResolvedValueOnce('first').mockResolvedValueOnce('second');
    render(<Loader loader={loader} />);
    await waitFor(() => expect(screen.getByTestId('data').textContent).toBe('first'));
    fireEvent.click(screen.getByRole('button', { name: 'reload' }));
    await waitFor(() => expect(screen.getByTestId('data').textContent).toBe('second'));
    expect(loader).toHaveBeenCalledTimes(2);
  });

  it('reruns the loader when a dependency changes', async () => {
    function Keyed() {
      const [key, setKey] = useState('a');
      return (
        <>
          <Loader loader={() => Promise.resolve(`value-${key}`)} deps={[key]} />
          <button onClick={() => setKey('b')}>switch</button>
        </>
      );
    }
    render(<Keyed />);
    await waitFor(() => expect(screen.getByTestId('data').textContent).toBe('value-a'));
    fireEvent.click(screen.getByRole('button', { name: 'switch' }));
    await waitFor(() => expect(screen.getByTestId('data').textContent).toBe('value-b'));
  });

  it('ignores a stale response when a newer load has started', async () => {
    const first = deferred<string>();
    const second = deferred<string>();
    const loader = vi.fn().mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);
    render(<Loader loader={loader} />);
    fireEvent.click(screen.getByRole('button', { name: 'reload' }));
    await act(async () => {
      second.resolve('fresh');
    });
    await waitFor(() => expect(screen.getByTestId('data').textContent).toBe('fresh'));
    await act(async () => {
      first.resolve('stale');
    });
    expect(screen.getByTestId('data').textContent).toBe('fresh');
  });

  it('ignores a stale error as well', async () => {
    const first = deferred<string>();
    const second = deferred<string>();
    const loader = vi.fn().mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);
    render(<Loader loader={loader} />);
    fireEvent.click(screen.getByRole('button', { name: 'reload' }));
    await act(async () => {
      second.resolve('ok');
    });
    await act(async () => {
      first.reject(new Error('late failure'));
    });
    expect(screen.getByTestId('error').textContent).toBe('no-error');
    expect(screen.getByTestId('data').textContent).toBe('ok');
  });
});

describe('usePolling', () => {
  function Poller({ fn, ms }: { fn: () => void; ms: number }) {
    usePolling(fn, ms);
    return null;
  }

  it('calls the callback on each interval while the tab is visible', () => {
    vi.useFakeTimers();
    const fn = vi.fn();
    render(<Poller fn={fn} ms={1000} />);
    act(() => {
      vi.advanceTimersByTime(3000);
    });
    expect(fn).toHaveBeenCalledTimes(3);
  });

  it('skips ticks while the document is hidden', () => {
    vi.useFakeTimers();
    const fn = vi.fn();
    const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden');
    render(<Poller fn={fn} ms={1000} />);
    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(fn).not.toHaveBeenCalled();
    visibility.mockReturnValue('visible');
    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(fn).toHaveBeenCalledTimes(1);
  });

  it('stops polling after unmount', () => {
    vi.useFakeTimers();
    const fn = vi.fn();
    const { unmount } = render(<Poller fn={fn} ms={500} />);
    unmount();
    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(fn).not.toHaveBeenCalled();
  });
});
