import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { AboutPage } from './AboutPage';
import { PRD_MAP, REFERENCE_APPS } from '../../content/about';
import { renderWithProviders } from '../../test/render';

describe('AboutPage', () => {
  it('reports how many PRDs are mapped and how many are marked implemented', () => {
    renderWithProviders(<AboutPage />);
    const implemented = PRD_MAP.filter((p) => p.status === 'Implemented').length;
    const kpis = document.querySelectorAll('.kpi-value');
    expect(kpis[0].textContent).toBe(String(PRD_MAP.length));
    expect(kpis[1].textContent).toBe(String(implemented));
    expect(kpis[2].textContent).toBe(String(REFERENCE_APPS.length));
  });

  it('lists every PRD with its module and a status pill', () => {
    renderWithProviders(<AboutPage />);
    expect(screen.getByRole('table')).toBeTruthy();
    expect(screen.getByText(PRD_MAP[0].title)).toBeTruthy();
    expect(screen.getByText('PRD-014')).toBeTruthy();
    expect(screen.getAllByText('In progress').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Designed').length).toBeGreaterThan(0);
  });

  it('shows the architecture layers, reference apps and the delivery plan', () => {
    renderWithProviders(<AboutPage />);
    expect(screen.getByText('What the project is')).toBeTruthy();
    expect(screen.getByRole('heading', { name: REFERENCE_APPS[0].name })).toBeTruthy();
    expect(screen.getByText('Phased delivery plan')).toBeTruthy();
    expect(screen.getByRole('img', { name: /Architecture data flow/ })).toBeTruthy();
  });
});
