import { describe, expect, it } from 'vitest';
import type { OpenApiDocument } from '../api/types';
import { filterOperations, flattenOperations, groupByTag, isSimpleGet, requestSchemaName } from './openapi';

const doc: OpenApiDocument = {
  openapi: '3.1.0',
  info: { title: 'Agent Platform', version: '1.0.0' },
  tags: [{ name: 'runs' }, { name: 'agents' }],
  paths: {
    '/v1/agents': {
      get: { tags: ['agents'], summary: 'List agents', responses: { '200': {}, '401': {} } },
      post: {
        tags: ['agents'],
        summary: 'Create agent',
        requestBody: { content: { 'application/json': { schema: { $ref: '#/components/schemas/AgentCreate' } } } },
        responses: { '201': {} },
      },
    },
    '/v1/runs/{run_id}': {
      get: { tags: ['runs'], summary: 'Get run', responses: { '200': {}, '404': {} } },
    },
    '/health/live': {
      get: { summary: 'Liveness', responses: { '200': {} } },
    },
  },
};

describe('OpenAPI helpers', () => {
  it('flattens every path and method, with an Other tag fallback', () => {
    const ops = flattenOperations(doc);
    expect(ops.map((o) => `${o.method} ${o.path}`)).toEqual([
      'GET /v1/agents',
      'POST /v1/agents',
      'GET /v1/runs/{run_id}',
      'GET /health/live',
    ]);
    expect(ops[3].tag).toBe('Other');
  });

  it('groups by tag in the document tag order', () => {
    const groups = groupByTag(flattenOperations(doc), ['runs', 'agents']);
    expect(groups.map(([tag]) => tag)).toEqual(['runs', 'agents', 'Other']);
  });

  it('filters by path, summary or tag, case-insensitively', () => {
    const ops = flattenOperations(doc);
    expect(filterOperations(ops, 'LIVENESS').map((o) => o.path)).toEqual(['/health/live']);
    expect(filterOperations(ops, 'runs/{run_id}')).toHaveLength(1);
    expect(filterOperations(ops, '')).toHaveLength(4);
  });

  it('reads the request body schema name from its $ref', () => {
    const post = doc.paths['/v1/agents'].post;
    expect(requestSchemaName(post)).toBe('AgentCreate');
    expect(requestSchemaName(doc.paths['/v1/agents'].get)).toBeNull();
  });

  it('marks only parameter-free GET operations as try-able', () => {
    const ops = flattenOperations(doc);
    expect(isSimpleGet(ops[0])).toBe(true);
    expect(isSimpleGet(ops[2])).toBe(false);
    expect(isSimpleGet(ops[1])).toBe(false);
  });
});
