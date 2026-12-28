import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { ApiError } from '../api/client';
import { ErrorBanner, StatusPill, TabBar } from './ui';
import { useState } from 'react';

describe('ErrorBanner', () => {
  it('shows the message, code and trace id in an alert region', () => {
    render(<ErrorBanner error={new ApiError(500, { code: 'internal', message: 'Something broke', trace_id: 'tr-42' })} />);
    const alert = screen.getByRole('alert');
    expect(alert.textContent).toContain('Something broke');
    expect(alert.textContent).toContain('internal');
    expect(alert.textContent).toContain('tr-42');
  });

  it('renders nothing when there is no error', () => {
    const { container } = render(<ErrorBanner error={null} />);
    expect(container.innerHTML).toBe('');
  });

  it('renders model text as plain text, never as markup', () => {
    render(<ErrorBanner error={new ApiError(400, { code: 'bad', message: '<img src=x onerror=alert(1)>', trace_id: 't' })} />);
    expect(document.querySelector('img')).toBeNull();
    expect(screen.getByRole('alert').textContent).toContain('<img src=x');
  });
});

describe('StatusPill', () => {
  it('exposes the raw status as a data attribute and a readable label', () => {
    const { container } = render(<StatusPill status="waiting_approval" />);
    const pill = container.querySelector('[data-status="waiting_approval"]');
    expect(pill?.textContent).toBe('waiting approval');
  });
});

describe('TabBar', () => {
  it('switches the selected tab on click', () => {
    function Harness() {
      const [active, setActive] = useState('a');
      return (
        <TabBar
          label="Sets"
          active={active}
          onChange={setActive}
          tabs={[
            { id: 'a', label: 'Alpha' },
            { id: 'b', label: 'Beta' },
          ]}
        />
      );
    }
    render(<Harness />);
    expect(screen.getByRole('tab', { name: 'Alpha' }).getAttribute('aria-selected')).toBe('true');
    fireEvent.click(screen.getByRole('tab', { name: 'Beta' }));
    expect(screen.getByRole('tab', { name: 'Beta' }).getAttribute('aria-selected')).toBe('true');
  });
});
