import { fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { downloadJson, MemoryPage } from './MemoryPage';
import { mockFetch, reply } from '../../test/fetchMock';
import { ADMIN_USER, makeMemory, READER_USER } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

const WRITER = { ...READER_USER, permissions: ['memory:read', 'memory:write'] };
const SETTINGS = ['GET', '/v1/memory/settings', reply({ enabled: true })] as const;

/** The store form and the principal loader both have a "Principal id" field; the loader comes second. */
function loaderPrincipal(): HTMLElement {
  const inputs = screen.getAllByLabelText('Principal id');
  return inputs[inputs.length - 1];
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe('MemoryPage', () => {
  it('shows whether tenant memory is enabled and lets a writer toggle it', async () => {
    const http = mockFetch([
      [...SETTINGS],
      ['PUT', '/v1/memory/settings', (call) => reply(call.body as object)],
    ]);
    renderWithProviders(<MemoryPage />, { user: WRITER });
    const toggle = await screen.findByRole('switch', { name: 'Tenant memory enabled' });
    expect(screen.getByText('Enabled')).toBeTruthy();
    fireEvent.click(toggle);
    expect(await screen.findByText('Tenant memory disabled')).toBeTruthy();
    expect(http.to('PUT', '/v1/memory/settings')[0].body).toEqual({ enabled: false });
  });

  it('makes the switch read-only for a user without memory:write', async () => {
    mockFetch([[...SETTINGS]]);
    renderWithProviders(<MemoryPage />, { user: { ...READER_USER, permissions: ['memory:read'] } });
    const toggle = (await screen.findByRole('switch', { name: 'Tenant memory enabled' })) as HTMLInputElement;
    expect(toggle.disabled).toBe(true);
    expect(screen.getByText('Requires memory:write.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Delete principal memory' })).toBeNull();
  });

  it('stores a semantic fact for a principal with the source and confidence provided', async () => {
    const http = mockFetch([
      [...SETTINGS],
      ['POST', '/v1/memory', reply(makeMemory(), 201)],
    ]);
    renderWithProviders(<MemoryPage />, { user: WRITER });
    await screen.findByRole('switch');
    fireEvent.change(screen.getAllByLabelText('Principal id')[0], { target: { value: ' user-7 ' } });
    fireEvent.change(screen.getByLabelText('Fact'), { target: { value: 'Prefers email' } });
    fireEvent.change(screen.getByLabelText('Source'), { target: { value: 'crm' } });
    fireEvent.change(screen.getByLabelText('Confidence (0 to 1)'), { target: { value: '0.75' } });
    fireEvent.click(screen.getByRole('button', { name: 'Store fact' }));

    expect(await screen.findByText('Semantic memory stored')).toBeTruthy();
    expect(http.to('POST', '/v1/memory')[0].body).toEqual({
      principal_id: 'user-7',
      memory_type: 'semantic',
      content: { fact: 'Prefers email' },
      provenance: { source: 'crm', confidence: 0.75 },
    });
  });

  it('loads a principal and filters its memory by type', async () => {
    const http = mockFetch([
      [...SETTINGS],
      ['GET', '/v1/memory', reply({ items: [makeMemory()], next_cursor: null })],
    ]);
    renderWithProviders(<MemoryPage />, { user: WRITER });
    await screen.findByRole('switch');
    expect(screen.getByText('Choose a principal')).toBeTruthy();
    fireEvent.change(loaderPrincipal(), { target: { value: 'user-42' } });
    fireEvent.change(screen.getByLabelText('Memory type'), { target: { value: 'semantic' } });
    fireEvent.click(screen.getByRole('button', { name: 'Load principal' }));

    expect(await screen.findByText(/Prefers email/)).toBeTruthy();
    expect(screen.getByText('provenance: {"source":"admin-ui","confidence":0.9}')).toBeTruthy();
    const [call] = http.to('GET', '/v1/memory');
    expect(call.query.get('principal_id')).toBe('user-42');
    expect(call.query.get('memory_type')).toBe('semantic');
  });

  it('shows the empty state for a principal with no records of that type', async () => {
    mockFetch([
      [...SETTINGS],
      ['GET', '/v1/memory', reply({ items: [], next_cursor: null })],
    ]);
    renderWithProviders(<MemoryPage />, { user: WRITER });
    await screen.findByRole('switch');
    fireEvent.change(loaderPrincipal(), { target: { value: 'nobody' } });
    fireEvent.click(screen.getByRole('button', { name: 'Load principal' }));
    expect(await screen.findByText('No memory records')).toBeTruthy();
  });

  it('exports a principal as a JSON download', async () => {
    const createUrl = vi.fn(() => 'blob:memory-1');
    const revoke = vi.fn();
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: createUrl, revokeObjectURL: revoke }));
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);
    mockFetch([
      [...SETTINGS],
      ['GET', '/v1/memory', reply({ items: [makeMemory()], next_cursor: null })],
      ['GET', '/v1/memory/principals/user-42/export', reply({ principal_id: 'user-42', records: [makeMemory()] })],
    ]);
    renderWithProviders(<MemoryPage />, { user: WRITER });
    await screen.findByRole('switch');
    fireEvent.change(loaderPrincipal(), { target: { value: 'user-42' } });
    fireEvent.click(screen.getByRole('button', { name: 'Load principal' }));
    await screen.findByText(/Prefers email/);

    fireEvent.click(screen.getByRole('button', { name: 'Export JSON' }));
    expect(await screen.findByText('Exported 1 record(s)')).toBeTruthy();
    expect(createUrl).toHaveBeenCalledTimes(1);
    expect(click).toHaveBeenCalledTimes(1);
    expect(revoke).toHaveBeenCalledWith('blob:memory-1');
  });

  it('erases a principal only after confirmation and reloads the records', async () => {
    const http = mockFetch([
      [...SETTINGS],
      ['GET', '/v1/memory', reply({ items: [makeMemory()], next_cursor: null })],
      ['DELETE', '/v1/memory/principals/user-42', reply({ deleted: 3 })],
    ]);
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true);
    renderWithProviders(<MemoryPage />, { user: WRITER });
    await screen.findByRole('switch');
    fireEvent.change(loaderPrincipal(), { target: { value: 'user-42' } });
    fireEvent.click(screen.getByRole('button', { name: 'Load principal' }));
    await screen.findByText(/Prefers email/);
    fireEvent.click(screen.getByRole('button', { name: 'Delete principal memory' }));

    expect(confirm).toHaveBeenCalledWith('Delete all memory for principal user-42? This cannot be undone.');
    expect(await screen.findByText('Deleted 3 record(s)')).toBeTruthy();
    await waitFor(() => expect(http.to('GET', '/v1/memory')).toHaveLength(2));
  });

  it('does not erase when the operator cancels the confirmation', async () => {
    const http = mockFetch([
      [...SETTINGS],
      ['GET', '/v1/memory', reply({ items: [makeMemory()], next_cursor: null })],
    ]);
    vi.spyOn(window, 'confirm').mockReturnValue(false);
    renderWithProviders(<MemoryPage />, { user: WRITER });
    await screen.findByRole('switch');
    fireEvent.change(loaderPrincipal(), { target: { value: 'user-42' } });
    fireEvent.click(screen.getByRole('button', { name: 'Load principal' }));
    await screen.findByText(/Prefers email/);
    fireEvent.click(screen.getByRole('button', { name: 'Delete principal memory' }));
    expect(http.to('DELETE', '/v1/memory/principals/user-42')).toHaveLength(0);
  });

  it('reports a settings failure as a toast and shows the settings error', async () => {
    mockFetch([
      ['GET', '/v1/memory/settings', reply({ code: 'internal', message: 'Settings store down', trace_id: 'tr-m' }, 500)],
    ]);
    renderWithProviders(<MemoryPage />, { user: WRITER });
    expect((await screen.findByRole('alert')).textContent).toContain('Settings store down');
  });

  it('shows not-permitted when the server refuses the principal memory list', async () => {
    mockFetch([
      [...SETTINGS],
      ['GET', '/v1/memory', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
    ]);
    renderWithProviders(<MemoryPage />, { user: ADMIN_USER });
    await screen.findByRole('switch');
    fireEvent.change(loaderPrincipal(), { target: { value: 'user-42' } });
    fireEvent.click(screen.getByRole('button', { name: 'Load principal' }));
    expect(await screen.findByText('Not permitted')).toBeTruthy();
  });
});

describe('downloadJson', () => {
  it('saves the data as a named JSON file and cleans up the object URL', () => {
    const createUrl = vi.fn(() => 'blob:json-1');
    const revoke = vi.fn();
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: createUrl, revokeObjectURL: revoke }));
    let download = '';
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      download = this.download;
    });
    downloadJson('memory-x.json', { a: 1 });
    expect(download).toBe('memory-x.json');
    expect(createUrl).toHaveBeenCalledWith(expect.any(Blob));
    expect(revoke).toHaveBeenCalledWith('blob:json-1');
    expect(document.querySelector('a[download]')).toBeNull();
  });
});
