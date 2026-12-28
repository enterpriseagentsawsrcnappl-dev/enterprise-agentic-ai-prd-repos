import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { CodeExplainerPage } from './CodeExplainerPage';
import { CODE_TOPICS } from '../../content/codeExplainer';
import { renderWithProviders } from '../../test/render';

describe('CodeExplainerPage', () => {
  it('starts on the first topic with its purpose, key files, excerpt and notes', () => {
    renderWithProviders(<CodeExplainerPage />);
    const first = CODE_TOPICS[0];
    expect(screen.getByRole('heading', { name: first.title })).toBeTruthy();
    expect(screen.getByText(first.purpose, { exact: false })).toBeTruthy();
    expect(screen.getByText(first.filePaths[0])).toBeTruthy();
    expect(screen.getByLabelText(`Code excerpt for ${first.title}`).textContent).toBe(first.snippet);
    expect(screen.getByText(first.notice[0])).toBeTruthy();
  });

  it('switches to another topic from the tab bar', () => {
    renderWithProviders(<CodeExplainerPage />);
    const target = CODE_TOPICS.find((t) => t.id === 'sse');
    if (!target) throw new Error('sse topic missing');
    fireEvent.click(screen.getByRole('tab', { name: target.title }));
    expect(screen.getByRole('tab', { name: target.title }).getAttribute('aria-selected')).toBe('true');
    expect(screen.getByLabelText(`Code excerpt for ${target.title}`).textContent).toBe(target.snippet);
    expect(screen.getByRole('tabpanel', { name: target.title })).toBeTruthy();
  });
});
