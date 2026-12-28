import type { OpenApiDocument, OpenApiOperation } from '../api/types';

export const HTTP_METHODS = ['get', 'post', 'put', 'patch', 'delete'] as const;

export interface FlatOperation {
  method: string;
  path: string;
  tag: string;
  op: OpenApiOperation;
}

/** Flattens paths x methods into a list, tagged with the first tag (or "Other"). */
export function flattenOperations(doc: OpenApiDocument): FlatOperation[] {
  const out: FlatOperation[] = [];
  for (const [path, methods] of Object.entries(doc.paths ?? {})) {
    for (const method of HTTP_METHODS) {
      const op = methods[method];
      if (!op) continue;
      out.push({ method: method.toUpperCase(), path, tag: op.tags?.[0] ?? 'Other', op });
    }
  }
  return out;
}

/** Groups flat operations by tag, keeping the document's tag order where possible. */
export function groupByTag(items: FlatOperation[], tagOrder: string[] = []): [string, FlatOperation[]][] {
  const map = new Map<string, FlatOperation[]>();
  for (const item of items) map.set(item.tag, [...(map.get(item.tag) ?? []), item]);
  const ordered = [...tagOrder.filter((t) => map.has(t)), ...[...map.keys()].filter((t) => !tagOrder.includes(t))];
  return ordered.map((t) => [t, map.get(t) ?? []]);
}

/** Case-insensitive search across method, path, summary, description and tag. */
export function filterOperations(items: FlatOperation[], query: string): FlatOperation[] {
  const q = query.trim().toLowerCase();
  if (!q) return items;
  return items.filter((i) =>
    `${i.method} ${i.path} ${i.op.summary ?? ''} ${i.op.description ?? ''} ${i.tag}`.toLowerCase().includes(q),
  );
}

/** Name of the component schema used as the request body, e.g. "RunCreate". */
export function requestSchemaName(op: OpenApiOperation): string | null {
  const content = op.requestBody?.content;
  if (!content) return null;
  const schema = content['application/json']?.schema ?? Object.values(content)[0]?.schema;
  if (!schema) return null;
  if (schema.$ref) return schema.$ref.split('/').pop() ?? null;
  return schema.type ?? 'object';
}

/** True when the path has no {placeholders}, so it can be called with a single GET. */
export function isSimpleGet(item: FlatOperation): boolean {
  return item.method === 'GET' && !item.path.includes('{');
}
