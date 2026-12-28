import { afterEach, beforeEach, vi } from 'vitest';
import { cleanup } from '@testing-library/react';
import { takeUnmatched } from './fetchMock';

// jsdom has no matchMedia. Report reduced motion so animated counters show their final value at once.
beforeEach(() => {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query.includes('reduce'),
    media: query,
    onchange: null,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    addListener: () => undefined,
    removeListener: () => undefined,
    dispatchEvent: () => false,
  }));
});

// Vitest runs without globals, so Testing Library cannot register its own cleanup.
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  sessionStorage.clear();
  // A request that no test mocked means the page called an unexpected endpoint.
  const unmatched = takeUnmatched();
  if (unmatched.length > 0) {
    throw new Error(`Unmocked requests: ${unmatched.map((c) => `${c.method} ${c.path}`).join(', ')}`);
  }
});
