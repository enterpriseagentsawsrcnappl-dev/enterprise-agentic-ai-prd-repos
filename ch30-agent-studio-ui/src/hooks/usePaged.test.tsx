import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { usePaged } from './usePaged';
import type { Page } from '../api/types';

interface Item {
  id: string;
}

type Params = { limit: number; cursor?: string };

function Paged({ fetcher, deps = ['k'] }: { fetcher: (p: Params) => Promise<Page<Item>>; deps?: string[] }) {
  const state = usePaged<Item>(fetcher, (i) => i.id, deps);
  return (
    <div>
      <p data-testid="loading">{state.loading ? 'loading' : 'idle'}</p>
      <p data-testid="more">{state.loadingMore ? 'loading-more' : 'more-idle'}</p>
      <ul>
        {state.items.map((i) => (
          <li key={i.id}>{i.id}</li>
        ))}
      </ul>
      <p data-testid="has-more">{state.hasMore ? 'has-more' : 'done'}</p>
      <p data-testid="forbidden">{state.forbidden ? 'forbidden' : 'allowed'}</p>
      <p data-testid="error">{state.error instanceof Error ? state.error.message : 'no-error'}</p>
      <button onClick={state.loadMore}>load more</button>
      <button onClick={state.reload}>reload</button>
    </div>
  );
}

describe('usePaged', () => {
  it('loads the first page with the default limit and reports more pages', async () => {
    const fetcher = vi.fn(async () => ({ items: [{ id: 'a' }, { id: 'b' }], next_cursor: 'c2' }));
    render(<Paged fetcher={fetcher} />);
    await waitFor(() => expect(screen.getByTestId('loading').textContent).toBe('idle'));
    expect(fetcher).toHaveBeenCalledWith({ limit: 25 });
    expect(screen.getAllByRole('listitem').map((li) => li.textContent)).toEqual(['a', 'b']);
    expect(screen.getByTestId('has-more').textContent).toBe('has-more');
  });

  it('appends the next page using the cursor and drops duplicate items', async () => {
    const fetcher = vi
      .fn<(p: Params) => Promise<Page<Item>>>()
      .mockResolvedValueOnce({ items: [{ id: 'a' }, { id: 'b' }], next_cursor: 'c2' })
      .mockResolvedValueOnce({ items: [{ id: 'b' }, { id: 'c' }], next_cursor: null });
    render(<Paged fetcher={fetcher} />);
    await waitFor(() => expect(screen.getAllByRole('listitem')).toHaveLength(2));

    fireEvent.click(screen.getByRole('button', { name: 'load more' }));
    await waitFor(() => expect(screen.getAllByRole('listitem').map((li) => li.textContent)).toEqual(['a', 'b', 'c']));
    expect(fetcher).toHaveBeenLastCalledWith({ limit: 25, cursor: 'c2' });
    expect(screen.getByTestId('has-more').textContent).toBe('done');
  });

  it('does nothing on load more when the list is exhausted', async () => {
    const fetcher = vi.fn(async () => ({ items: [{ id: 'a' }], next_cursor: null }));
    render(<Paged fetcher={fetcher} />);
    await waitFor(() => expect(screen.getAllByRole('listitem')).toHaveLength(1));
    fireEvent.click(screen.getByRole('button', { name: 'load more' }));
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it('keeps the list and records the error when a later page fails', async () => {
    const fetcher = vi
      .fn<(p: Params) => Promise<Page<Item>>>()
      .mockResolvedValueOnce({ items: [{ id: 'a' }], next_cursor: 'c2' })
      .mockRejectedValueOnce(new Error('page two failed'));
    render(<Paged fetcher={fetcher} />);
    await waitFor(() => expect(screen.getAllByRole('listitem')).toHaveLength(1));
    fireEvent.click(screen.getByRole('button', { name: 'load more' }));
    await waitFor(() => expect(screen.getByTestId('error').textContent).toBe('page two failed'));
    expect(screen.getAllByRole('listitem')).toHaveLength(1);
    await waitFor(() => expect(screen.getByTestId('more').textContent).toBe('more-idle'));
  });

  it('flags a 403 on the first page as forbidden and empties the list', async () => {
    const { ApiError } = await import('../api/client');
    const fetcher = vi.fn(async () => {
      throw new ApiError(403, { message: 'no access' });
    });
    render(<Paged fetcher={fetcher} />);
    await waitFor(() => expect(screen.getByTestId('forbidden').textContent).toBe('forbidden'));
    expect(screen.queryAllByRole('listitem')).toHaveLength(0);
  });

  it('refetches from the first page when reload is called', async () => {
    const fetcher = vi.fn(async () => ({ items: [{ id: 'a' }], next_cursor: null }));
    render(<Paged fetcher={fetcher} />);
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1));
    fireEvent.click(screen.getByRole('button', { name: 'reload' }));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2));
    expect(fetcher).toHaveBeenLastCalledWith({ limit: 25 });
  });

  it('refetches when a dependency changes', async () => {
    const fetcher = vi.fn(async () => ({ items: [{ id: 'a' }], next_cursor: null }));
    const { rerender } = render(<Paged fetcher={fetcher} deps={['one']} />);
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1));
    rerender(<Paged fetcher={fetcher} deps={['two']} />);
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2));
  });
});
