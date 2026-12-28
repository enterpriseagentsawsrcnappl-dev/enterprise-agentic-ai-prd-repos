import type { CSSProperties } from 'react';

interface FlowNode {
  id: string;
  label: string;
  sub: string;
  x: number;
  y: number;
  layer: 'client' | 'api' | 'runtime' | 'platform' | 'data';
}

// Snake layout: row 1 left to right, then row 2 right to left.
const NODES: FlowNode[] = [
  { id: 'browser', label: 'Browser', sub: 'same-origin only', x: 110, y: 80, layer: 'client' },
  { id: 'ui', label: 'React UI', sub: 'Agent Studio', x: 340, y: 80, layer: 'client' },
  { id: 'api', label: 'FastAPI API', sub: 'auth · RBAC · rate limit', x: 570, y: 80, layer: 'api' },
  { id: 'runtime', label: 'Agent Hub / Runtime', sub: 'LangGraph · Strands adapters', x: 800, y: 80, layer: 'runtime' },
  { id: 'llm', label: 'LLM Gateway', sub: 'Azure OpenAI or offline', x: 800, y: 250, layer: 'runtime' },
  { id: 'mcp', label: 'MCP Tool Registry', sub: 'in-process MCP servers', x: 570, y: 250, layer: 'platform' },
  { id: 'opa', label: 'OPA Policy', sub: 'Rego decisions', x: 340, y: 250, layer: 'platform' },
  { id: 'pg', label: 'PostgreSQL + pgvector', sub: 'state, audit, vectors', x: 110, y: 250, layer: 'data' },
];

const NODE_W = 170;
const NODE_H = 62;

const LAYER_CLASS: Record<FlowNode['layer'], string> = {
  client: 'node-client',
  api: 'node-api',
  runtime: 'node-runtime',
  platform: 'node-platform',
  data: 'node-data',
};

const byId = Object.fromEntries(NODES.map((n) => [n.id, n]));

interface Segment {
  from: string;
  to: string;
  delay: number;
}

const SEGMENTS: Segment[] = [
  { from: 'browser', to: 'ui', delay: 0 },
  { from: 'ui', to: 'api', delay: 0.6 },
  { from: 'api', to: 'runtime', delay: 1.2 },
  { from: 'runtime', to: 'llm', delay: 1.8 },
  { from: 'llm', to: 'mcp', delay: 2.4 },
  { from: 'mcp', to: 'opa', delay: 3.0 },
  { from: 'opa', to: 'pg', delay: 3.6 },
];

/** Start and end points on the node edges for a segment between two nodes. */
function edgePoints(a: FlowNode, b: FlowNode): { x1: number; y1: number; x2: number; y2: number } {
  if (a.y === b.y) {
    const dir = b.x > a.x ? 1 : -1;
    return { x1: a.x + (dir * NODE_W) / 2, y1: a.y, x2: b.x - (dir * NODE_W) / 2, y2: a.y };
  }
  const dir = b.y > a.y ? 1 : -1;
  return { x1: a.x, y1: a.y + (dir * NODE_H) / 2, x2: b.x, y2: b.y - (dir * NODE_H) / 2 };
}

/** Animated architecture infographic. Dots travel along each path with CSS keyframes. */
export function ArchitectureFlow() {
  return (
    <figure className="arch" aria-labelledby="arch-caption">
      <svg viewBox="0 0 1000 340" role="img" aria-label="Architecture data flow from browser to PostgreSQL with pgvector" className="arch-svg">
        <defs>
          <linearGradient id="flow-grad" x1="0" x2="1">
            <stop offset="0%" stopColor="var(--accent)" />
            <stop offset="100%" stopColor="var(--accent-2)" />
          </linearGradient>
        </defs>
        {SEGMENTS.map((s) => {
          const a = byId[s.from];
          const b = byId[s.to];
          const p = edgePoints(a, b);
          const dx = p.x2 - p.x1;
          const dy = p.y2 - p.y1;
          return (
            <g key={`${s.from}-${s.to}`}>
              <line x1={p.x1} y1={p.y1} x2={p.x2} y2={p.y2} className="flow-line" stroke="url(#flow-grad)" />
              <g transform={`translate(${p.x1} ${p.y1})`}>
                <circle r={5} className="flow-dot" style={{ '--dx': `${dx}px`, '--dy': `${dy}px`, animationDelay: `${s.delay}s` } as CSSProperties} />
              </g>
            </g>
          );
        })}
        {NODES.map((n) => (
          <g key={n.id} className={`arch-node ${LAYER_CLASS[n.layer]}`} transform={`translate(${n.x - NODE_W / 2} ${n.y - NODE_H / 2})`}>
            <rect width={NODE_W} height={NODE_H} rx={12} />
            <text x={NODE_W / 2} y={26} textAnchor="middle" className="node-label">{n.label}</text>
            <text x={NODE_W / 2} y={46} textAnchor="middle" className="node-sub">{n.sub}</text>
          </g>
        ))}
        <g className="arch-band" transform="translate(40 318)">
          <rect width={920} height={20} rx={10} className="band-rect" />
          <text x={460} y={14} textAnchor="middle" className="band-text">Redis 7 (rate-limit counters, cache) · OpenTelemetry traces and metrics across every hop</text>
        </g>
      </svg>
      <figcaption id="arch-caption" className="muted small">
        Request path: browser to React UI to FastAPI (auth, RBAC, rate limit), then the agent runtime, LLM gateway, MCP tool registry, OPA policy and PostgreSQL with pgvector.
      </figcaption>
    </figure>
  );
}
