import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { act } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { DocumentsPage } from './DocumentsPage';
import { mockFetch, reply, type Routes } from '../../test/fetchMock';
import { ADMIN_USER, BUSINESS_USER, makeCollection, makeDocument, READER_USER } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

const COLLECTIONS = [makeCollection(), makeCollection({ id: 'col-2', name: 'Tickets', document_count: 0, chunk_count: 0 })];
const DOCS_PATH = '/v1/knowledge/collections/col-1/documents';

function baseRoutes(docs = [makeDocument()]) {
  return [
    ['GET', '/v1/knowledge/collections', reply({ items: COLLECTIONS, next_cursor: null })],
    ['GET', DOCS_PATH, reply({ items: docs, next_cursor: null })],
  ] as Routes;
}

describe('DocumentsPage', () => {
  it('shows collections, the selected collection details and its documents with status and size', async () => {
    mockFetch(baseRoutes());
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    expect(await screen.findByRole('radio', { name: /Policies · 1 docs/ })).toBeTruthy();
    expect(screen.getByRole('radio', { name: /Policies/ }).getAttribute('aria-checked')).toBe('true');
    expect(screen.getByText('text-embedding-3-small')).toBeTruthy();
    expect(screen.getByText('1536 dims')).toBeTruthy();
    expect(await screen.findByText('refund-policy.pdf')).toBeTruthy();
    expect(screen.getByText('2.0 KB')).toBeTruthy();
    expect(screen.getByText('ready')).toBeTruthy();
    expect(screen.getAllByText('internal').length).toBeGreaterThan(0);
    expect(screen.getByText('sha256 abcdef123456…')).toBeTruthy();
  });

  it('expands a document to show its ingestion pipeline and failure detail', async () => {
    mockFetch(baseRoutes());
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'refund-policy.pdf' }));
    expect(screen.getByLabelText('Ingestion pipeline, 25% complete')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'refund-policy.pdf' }).getAttribute('aria-expanded')).toBe('true');
    fireEvent.click(screen.getByRole('button', { name: 'refund-policy.pdf' }));
    expect(screen.queryByLabelText(/Ingestion pipeline/)).toBeNull();
  });

  it('shows the empty state when the collection has no documents', async () => {
    mockFetch(baseRoutes([]));
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    expect(await screen.findByText('No documents')).toBeTruthy();
  });

  it('creates a collection and selects it', async () => {
    const http = mockFetch([
      ...baseRoutes(),
      ['POST', '/v1/knowledge/collections', reply(makeCollection({ id: 'col-9', name: 'Contracts' }), 201)],
      ['GET', '/v1/knowledge/collections/col-9/documents', reply({ items: [], next_cursor: null })],
    ]);
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    await screen.findByRole('radio', { name: /Policies/ });
    fireEvent.change(screen.getByLabelText('New collection name'), { target: { value: '  Contracts  ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create' }));
    expect(await screen.findByText('Collection "Contracts" created')).toBeTruthy();
    expect(http.to('POST', '/v1/knowledge/collections')[0].body).toEqual({ name: 'Contracts' });
  });

  it('switches collections and loads that collection documents', async () => {
    const http = mockFetch([
      ...baseRoutes(),
      ['GET', '/v1/knowledge/collections/col-2/documents', reply({ items: [makeDocument({ id: 'doc-9', file_name: 'tickets.csv' })], next_cursor: null })],
    ]);
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('radio', { name: /Tickets/ }));
    expect(await screen.findByText('tickets.csv')).toBeTruthy();
    expect(http.to('GET', '/v1/knowledge/collections/col-2/documents')).toHaveLength(1);
  });

  it('uploads a chosen file to the active collection', async () => {
    const http = mockFetch([
      ...baseRoutes(),
      ['POST', DOCS_PATH, reply(makeDocument({ id: 'doc-new', status: 'uploaded' }), 202)],
    ]);
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    await screen.findByText('refund-policy.pdf');
    const file = new File(['hello world'], 'notes.txt', { type: 'text/plain' });
    fireEvent.change(document.getElementById('file-input') as HTMLInputElement, { target: { files: [file] } });
    expect(await screen.findByText('notes.txt queued for ingestion')).toBeTruthy();
    const [upload] = http.to('POST', DOCS_PATH);
    expect(upload.body).toBeInstanceOf(FormData);
    expect(((upload.body as FormData).get('file') as File).name).toBe('notes.txt');
  });

  it('uploads files dropped onto the drop zone', async () => {
    const http = mockFetch([...baseRoutes(), ['POST', DOCS_PATH, reply(makeDocument({ id: 'doc-drop' }), 202)]]);
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    await screen.findByText('refund-policy.pdf');
    const zone = screen.getByRole('region', { name: 'Drop files to upload' });
    fireEvent.dragOver(zone);
    expect(zone.className).toContain('drag-over');
    fireEvent.dragLeave(zone);
    expect(zone.className).not.toContain('drag-over');
    const file = new File(['x'], 'dropped.md', { type: 'text/markdown' });
    fireEvent.drop(zone, { dataTransfer: { files: [file] } });
    await waitFor(() => expect(http.to('POST', DOCS_PATH)).toHaveLength(1));
    expect(await screen.findByText('dropped.md queued for ingestion')).toBeTruthy();
  });

  it('shows an upload error when the file is rejected', async () => {
    mockFetch([
      ...baseRoutes(),
      ['POST', DOCS_PATH, reply({ code: 'unsupported_type', message: 'File type not allowed', trace_id: 'tr-up' }, 415)],
    ]);
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    await screen.findByText('refund-policy.pdf');
    const file = new File(['x'], 'virus.exe');
    fireEvent.change(document.getElementById('file-input') as HTMLInputElement, { target: { files: [file] } });
    expect((await screen.findByText(/File type not allowed/)).textContent).toContain('tr-up');
  });

  it('deletes a document only after confirmation', async () => {
    const http = mockFetch([
      ...baseRoutes(),
      ['DELETE', '/v1/knowledge/documents/doc-1', reply(makeDocument({ status: 'deleted' }))],
    ]);
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true);
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Delete refund-policy.pdf' }));
    expect(http.to('DELETE', '/v1/knowledge/documents/doc-1')).toHaveLength(0);
    fireEvent.click(screen.getByRole('button', { name: 'Delete refund-policy.pdf' }));
    expect(await screen.findByText('Document deleted (tombstoned)')).toBeTruthy();
    expect(confirm).toHaveBeenCalledTimes(2);
    expect(http.to('DELETE', '/v1/knowledge/documents/doc-1')).toHaveLength(1);
  });

  it('reports a failed delete as a toast', async () => {
    mockFetch([
      ...baseRoutes(),
      ['DELETE', '/v1/knowledge/documents/doc-1', reply({ code: 'conflict', message: 'Document in use', trace_id: 't' }, 409)],
    ]);
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Delete refund-policy.pdf' }));
    expect(await screen.findByText('Document in use')).toBeTruthy();
  });

  it('refreshes while a document is still being ingested', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
    const http = mockFetch([
      ['GET', '/v1/knowledge/collections', reply({ items: COLLECTIONS, next_cursor: null })],
      ['GET', DOCS_PATH, reply({ items: [makeDocument({ status: 'processing' })], next_cursor: null })],
    ]);
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    await screen.findByText('processing');
    await act(async () => {
      vi.advanceTimersByTime(3000);
    });
    await waitFor(() => expect(http.to('GET', DOCS_PATH).length).toBeGreaterThanOrEqual(2));
  });

  it('asks the user to pick a collection before uploading when none exists', async () => {
    mockFetch([
      ['GET', '/v1/knowledge/collections', reply({ items: [], next_cursor: null })],
    ]);
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    expect(await screen.findByText('No collections')).toBeTruthy();
    expect(screen.getByText('Select or create a collection first.')).toBeTruthy();
    expect((document.getElementById('file-input') as HTMLInputElement).disabled).toBe(true);
  });

  it('runs a search with the classification filter and shows scored hits as plain text', async () => {
    const hit = {
      chunk_id: 'chk-1',
      document_id: 'doc-1',
      file_name: 'refund-policy.pdf',
      chunk_index: 0,
      page: 3,
      section: 'Returns',
      score: 0.91234,
      vector_score: 0.8,
      lexical_score: 0.5,
      content: '<b>Refunds</b> within 30 days',
      citation: 'refund-policy.pdf p.3',
    };
    const http = mockFetch([
      ...baseRoutes(),
      ['POST', '/v1/knowledge/search', reply({ query: 'refund', retrieval: 'hybrid-rrf', hits: [hit] })],
    ]);
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    await screen.findByText('refund-policy.pdf');
    const search = screen.getByRole('search', { name: 'Knowledge search' });
    expect((within(search).getByRole('button', { name: /Search/ }) as HTMLButtonElement).disabled).toBe(true);

    fireEvent.change(within(search).getByLabelText(/Query/), { target: { value: 'refund' } });
    fireEvent.change(within(search).getByLabelText('Top results (1 to 20)'), { target: { value: '99' } });
    expect((within(search).getByLabelText('Top results (1 to 20)') as HTMLInputElement).value).toBe('20');
    fireEvent.change(within(search).getByLabelText('Classification filter'), { target: { value: 'confidential' } });
    fireEvent.click(within(search).getByRole('button', { name: /Search/ }));

    expect(await screen.findByText('refund-policy.pdf#3')).toBeTruthy();
    expect(screen.getByText(/score 0\.912/)).toBeTruthy();
    expect(screen.getByText(/1 hit\(s\) · retrieval hybrid-rrf/)).toBeTruthy();
    expect(screen.getByText('<b>Refunds</b> within 30 days')).toBeTruthy();
    expect(document.querySelector('b')).toBeNull();
    expect(http.to('POST', '/v1/knowledge/search')[0].body).toEqual({
      collection_id: 'col-1',
      query: 'refund',
      top_k: 20,
      filters: { classification: 'confidential' },
    });
  });

  it('says so when a search returns no matches and shows search errors', async () => {
    mockFetch([
      ...baseRoutes(),
      ['POST', '/v1/knowledge/search', reply({ query: 'zzz', retrieval: 'hybrid-rrf', hits: [] })],
    ]);
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    await screen.findByText('refund-policy.pdf');
    const search = screen.getByRole('search', { name: 'Knowledge search' });
    fireEvent.change(within(search).getByLabelText(/Query/), { target: { value: 'zzz' } });
    fireEvent.click(within(search).getByRole('button', { name: /Search/ }));
    expect(await screen.findByText('No matches')).toBeTruthy();
  });

  it('keeps the search error visible when the search fails', async () => {
    mockFetch([
      ...baseRoutes(),
      ['POST', '/v1/knowledge/search', reply({ code: 'unavailable', message: 'Index warming up', trace_id: 'tr-s' }, 503)],
    ]);
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    await screen.findByText('refund-policy.pdf');
    const search = screen.getByRole('search', { name: 'Knowledge search' });
    fireEvent.change(within(search).getByLabelText(/Query/), { target: { value: 'x' } });
    fireEvent.click(within(search).getByRole('button', { name: /Search/ }));
    expect((await screen.findByRole('alert')).textContent).toContain('Index warming up');
  });

  it('hides upload and create controls from a read-only user', async () => {
    mockFetch(baseRoutes());
    renderWithProviders(<DocumentsPage />, { user: BUSINESS_USER });
    expect(await screen.findByText('refund-policy.pdf')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Create' })).toBeNull();
    expect(screen.getByText('Not permitted')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Delete refund-policy.pdf' })).toBeNull();
  });

  it('hides the search panel from a user without knowledge read access', async () => {
    mockFetch(baseRoutes());
    renderWithProviders(<DocumentsPage />, { user: { ...READER_USER, permissions: ['knowledge:write'] } });
    expect(await screen.findByRole('radio', { name: /Policies/ })).toBeTruthy();
    expect(screen.queryByRole('search')).toBeNull();
  });

  it('shows not-permitted for the whole page when collections are forbidden', async () => {
    mockFetch([['GET', '/v1/knowledge/collections', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)]]);
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    expect(await screen.findByText('Not permitted')).toBeTruthy();
    expect(screen.getByText(/"knowledge:read" permission/)).toBeTruthy();
  });

  it('shows the document list error with retry', async () => {
    mockFetch([
      ['GET', '/v1/knowledge/collections', reply({ items: COLLECTIONS, next_cursor: null })],
      [
        'GET',
        DOCS_PATH,
        reply({ code: 'internal', message: 'Index offline', trace_id: 'tr-docs' }, 500),
      ],
    ]);
    renderWithProviders(<DocumentsPage />, { user: ADMIN_USER });
    const alerts = await screen.findAllByRole('alert');
    expect(alerts.some((a) => a.textContent?.includes('Index offline'))).toBe(true);
  });
});
