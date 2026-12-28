import { act, fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useState } from 'react';
import {
  BarRow,
  Card,
  CountUp,
  EmptyState,
  ErrorBanner,
  Json,
  LoadMore,
  Modal,
  NotPermitted,
  PageHeader,
  Skeleton,
  Sparkline,
  Spinner,
  ToastProvider,
  UntrustedLabel,
  useToast,
} from './ui';

describe('PageHeader and Card', () => {
  it('renders the eyebrow, title, subtitle and actions', () => {
    render(<PageHeader eyebrow="Workspace" title="Runs" subtitle="Every run" actions={<button>Export</button>} />);
    expect(screen.getByRole('heading', { level: 1, name: 'Runs' })).toBeTruthy();
    expect(screen.getByText('Workspace')).toBeTruthy();
    expect(screen.getByText('Every run')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Export' })).toBeTruthy();
  });

  it('omits the optional parts when they are not given', () => {
    const { container } = render(<PageHeader title="Bare" />);
    expect(container.querySelector('.eyebrow')).toBeNull();
    expect(container.querySelector('.subtitle')).toBeNull();
    expect(container.querySelector('.page-actions')).toBeNull();
  });

  it('renders a card with a titled header and its aside', () => {
    render(
      <Card title="Recent" aside={<a href="/runs">View all</a>} className="extra">
        <p>body text</p>
      </Card>,
    );
    expect(screen.getByRole('heading', { level: 2, name: 'Recent' })).toBeTruthy();
    expect(screen.getByRole('link', { name: 'View all' })).toBeTruthy();
    expect(screen.getByText('body text').closest('section')?.className).toContain('extra');
  });

  it('renders a card without a header when there is no title or aside', () => {
    const { container } = render(<Card>plain</Card>);
    expect(container.querySelector('.card-head')).toBeNull();
  });
});

describe('feedback states', () => {
  it('shows a skeleton with a loading status region', () => {
    render(<Skeleton lines={4} />);
    expect(screen.getByRole('status', { name: 'Loading' }).querySelectorAll('.skeleton-line')).toHaveLength(4);
  });

  it('shows an empty state with a title and optional text', () => {
    render(<EmptyState title="No agents yet" text="Create one to start" />);
    expect(screen.getByRole('heading', { name: 'No agents yet' })).toBeTruthy();
    expect(screen.getByText('Create one to start')).toBeTruthy();
  });

  it('names the missing permission in the not-permitted message', () => {
    render(<NotPermitted permission="tools:manage" />);
    expect(screen.getByRole('heading', { name: 'Not permitted' })).toBeTruthy();
    expect(screen.getByText(/"tools:manage" permission/)).toBeTruthy();
  });

  it('gives a generic not-permitted message when no permission is named', () => {
    render(<NotPermitted />);
    expect(screen.getByText('Your role does not include access to this area.')).toBeTruthy();
  });

  it('offers a retry button on errors and calls it when clicked', () => {
    const onRetry = vi.fn();
    render(<ErrorBanner error={new Error('timeout')} onRetry={onRetry} />);
    expect(screen.getByRole('alert').textContent).toContain('timeout');
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('labels untrusted model output', () => {
    render(<UntrustedLabel />);
    expect(screen.getByText('untrusted content').getAttribute('title')).toMatch(/plain text/);
  });

  it('renders a spinner with an accessible label', () => {
    render(<Spinner label="Saving" />);
    expect(screen.getByRole('status', { name: 'Saving' })).toBeTruthy();
  });
});

describe('LoadMore', () => {
  it('renders nothing when there are no more pages', () => {
    const { container } = render(<LoadMore onClick={() => undefined} loading={false} visible={false} />);
    expect(container.innerHTML).toBe('');
  });

  it('calls onClick, and shows a busy label while loading', () => {
    const onClick = vi.fn();
    const { rerender } = render(<LoadMore onClick={onClick} loading={false} visible />);
    fireEvent.click(screen.getByRole('button', { name: 'Load more' }));
    expect(onClick).toHaveBeenCalledTimes(1);
    rerender(<LoadMore onClick={onClick} loading visible />);
    expect(screen.getByRole('button', { name: 'Loading...' }).hasAttribute('disabled')).toBe(true);
  });
});

describe('Modal', () => {
  it('renders nothing while closed', () => {
    const { container } = render(<Modal open={false} title="Hidden" onClose={() => undefined}>x</Modal>);
    expect(container.innerHTML).toBe('');
  });

  it('shows the dialog with body and footer when open', () => {
    render(
      <Modal open title="Confirm" onClose={() => undefined} footer={<button>Yes</button>}>
        <p>Are you sure?</p>
      </Modal>,
    );
    const dialog = screen.getByRole('dialog', { name: 'Confirm' });
    expect(dialog.textContent).toContain('Are you sure?');
    expect(screen.getByRole('button', { name: 'Yes' })).toBeTruthy();
  });

  it('closes from the close button, the Escape key and a backdrop click', () => {
    const onClose = vi.fn();
    render(
      <Modal open title="Close me" onClose={onClose}>
        <p>content</p>
      </Modal>,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Close dialog' }));
    fireEvent.keyDown(window, { key: 'Escape' });
    fireEvent.keyDown(window, { key: 'Enter' });
    fireEvent.mouseDown(document.querySelector('.modal-backdrop') as Element);
    expect(onClose).toHaveBeenCalledTimes(3);
  });

  it('does not close when the click starts inside the dialog', () => {
    const onClose = vi.fn();
    render(
      <Modal open title="Stay" onClose={onClose}>
        <p>inside</p>
      </Modal>,
    );
    fireEvent.mouseDown(screen.getByText('inside'));
    expect(onClose).not.toHaveBeenCalled();
  });
});

describe('ToastProvider', () => {
  function Notifier() {
    const toast = useToast();
    const [count, setCount] = useState(0);
    return (
      <>
        <button onClick={() => { toast('Saved', 'good'); setCount((c) => c + 1); }}>save</button>
        <button onClick={() => toast('Broke', 'bad')}>fail</button>
        <span>{count}</span>
      </>
    );
  }

  it('shows a message in the live region and removes it after a few seconds', () => {
    vi.useFakeTimers();
    render(
      <ToastProvider>
        <Notifier />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole('button', { name: 'save' }));
    fireEvent.click(screen.getByRole('button', { name: 'fail' }));
    const region = screen.getByRole('status');
    expect(region.getAttribute('aria-live')).toBe('polite');
    expect(screen.getByText('Saved').className).toContain('toast-good');
    expect(screen.getByText('Broke').className).toContain('toast-bad');
    act(() => {
      vi.advanceTimersByTime(4300);
    });
    expect(screen.queryByText('Saved')).toBeNull();
    vi.useRealTimers();
  });

  it('falls back to an info tone when none is given', () => {
    function Info() {
      const toast = useToast();
      return <button onClick={() => toast('Queued')}>queue</button>;
    }
    render(
      <ToastProvider>
        <Info />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole('button', { name: 'queue' }));
    expect(screen.getByText('Queued').className).toContain('toast-info');
  });

  it('uses a no-op toast outside the provider', () => {
    function Orphan() {
      const toast = useToast();
      return <button onClick={() => toast('ignored')}>orphan</button>;
    }
    render(<Orphan />);
    expect(() => fireEvent.click(screen.getByRole('button', { name: 'orphan' }))).not.toThrow();
    expect(screen.queryByText('ignored')).toBeNull();
  });
});

describe('CountUp', () => {
  it('shows the final value immediately when reduced motion is requested', () => {
    vi.stubGlobal(
      'matchMedia',
      vi.fn().mockImplementation(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })),
    );
    render(<CountUp value={1234} />);
    expect(screen.getByText('1,234')).toBeTruthy();
    vi.unstubAllGlobals();
  });

  it('animates towards the value and ends at the formatted total', () => {
    vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: () => undefined, removeEventListener: () => undefined }));
    vi.useFakeTimers({ toFake: ['requestAnimationFrame', 'cancelAnimationFrame', 'performance'] });
    render(<CountUp value={50} format={(n) => `${Math.round(n)} items`} duration={100} />);
    expect(screen.getByText('0 items')).toBeTruthy();
    act(() => {
      vi.advanceTimersByTime(60);
    });
    const mid = Number.parseInt(document.querySelector('.count-up')?.textContent ?? '0', 10);
    expect(mid).toBeGreaterThan(0);
    expect(mid).toBeLessThan(50);
    act(() => {
      vi.advanceTimersByTime(200);
    });
    expect(screen.getByText('50 items')).toBeTruthy();
    vi.useRealTimers();
  });
});

describe('Sparkline', () => {
  it('shows an empty state when there are no values', () => {
    render(<Sparkline values={[]} label="Runs per hour" />);
    expect(screen.getByText('No activity yet')).toBeTruthy();
  });

  it('draws a labelled chart with one point per value and a tooltip for each', () => {
    const { container } = render(<Sparkline values={[1, 4, 2]} label="Runs per hour" height={60} />);
    const chart = screen.getByRole('img', { name: 'Runs per hour' });
    expect(chart.getAttribute('viewBox')).toBe('0 0 320 60');
    expect(container.querySelectorAll('circle')).toHaveLength(3);
    expect(container.querySelector('circle title')?.textContent).toBe('1');
  });

  it('draws a single value without dividing by zero', () => {
    const { container } = render(<Sparkline values={[0]} label="Flat" />);
    expect(container.querySelectorAll('circle')).toHaveLength(1);
    expect(container.querySelector('path.spark-line')?.getAttribute('d')).toMatch(/^M0\.0,/);
  });
});

describe('BarRow', () => {
  it('shows the label and display value and exposes a meter', () => {
    render(<BarRow label="Storage" value={25} max={100} display="25%" tone="warn" />);
    expect(screen.getByText('Storage')).toBeTruthy();
    expect(screen.getByText('25%')).toBeTruthy();
    const meter = screen.getByRole('meter', { name: 'Storage' });
    expect(meter.getAttribute('aria-valuenow')).toBe('25');
  });

  it('clamps the fill between 0 and 100 percent', () => {
    const { container, rerender } = render(<BarRow label="Over" value={300} max={100} display="x" />);
    expect((container.querySelector('.bar-fill') as HTMLElement).style.width).toBe('100%');
    rerender(<BarRow label="Under" value={-5} max={100} display="x" tone="bad" />);
    expect((container.querySelector('.bar-fill') as HTMLElement).style.width).toBe('0%');
    rerender(<BarRow label="Zero max" value={5} max={0} display="x" />);
    expect((container.querySelector('.bar-fill') as HTMLElement).style.width).toBe('0%');
  });
});

describe('Json', () => {
  it('prints the value as indented text', () => {
    const { container } = render(<Json value={{ a: 1 }} />);
    expect(container.querySelector('pre')?.textContent).toBe('{\n  "a": 1\n}');
  });
});
