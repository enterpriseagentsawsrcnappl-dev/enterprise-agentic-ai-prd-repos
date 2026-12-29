import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from 'react';
import { formatApiError } from '../api/client';
import { Icon, type IconName } from './icons';

// ---------- Layout primitives ----------

export function PageHeader({
  title,
  subtitle,
  actions,
  eyebrow,
}: {
  title: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
  eyebrow?: ReactNode;
}) {
  return (
    <header className="page-header">
      <div>
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1>{title}</h1>
        {subtitle && <p className="subtitle">{subtitle}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function Card({
  children,
  className = '',
  delay = 0,
  title,
  aside,
}: {
  children: ReactNode;
  className?: string;
  delay?: number;
  title?: ReactNode;
  aside?: ReactNode;
}) {
  return (
    <section className={`card enter ${className}`} style={{ animationDelay: `${delay}ms` } as CSSProperties}>
      {(title || aside) && (
        <div className="card-head">
          {title && <h2>{title}</h2>}
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}

// ---------- Status and feedback ----------

const STATUS_TONE: Record<string, string> = {
  // agents
  draft: 'neutral',
  pending_approval: 'warn',
  active: 'good',
  disabled: 'muted',
  // runs
  queued: 'neutral',
  running: 'info',
  waiting_approval: 'warn',
  succeeded: 'good',
  failed: 'bad',
  cancelled: 'muted',
  // documents
  uploaded: 'neutral',
  processing: 'info',
  ready: 'good',
  deleted: 'muted',
  // approvals
  pending: 'warn',
  approved: 'good',
  rejected: 'bad',
  expired: 'muted',
  // connectors
  configured: 'neutral',
  enabled: 'good',
  error: 'bad',
  // policy and risk
  allow: 'good',
  deny: 'bad',
  available: 'good',
  unavailable: 'bad',
  read_only: 'good',
  internal_write: 'info',
  external_write: 'warn',
  destructive: 'bad',
  financial: 'bad',
  PASS: 'good',
  FAIL: 'bad',
  ok: 'good',
  error_span: 'bad',
};

export function StatusPill({ status, label }: { status: string; label?: string }) {
  const tone = STATUS_TONE[status] ?? 'neutral';
  return (
    <span className={`pill pill-${tone}`} data-status={status}>
      <span className="pill-dot" aria-hidden="true" />
      {label ?? status.replace(/_/g, ' ')}
    </span>
  );
}

export function Skeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div className="skeleton" role="status" aria-label="Loading">
      {Array.from({ length: lines }, (_, i) => (
        <div key={i} className="skeleton-line" style={{ width: `${95 - i * 12}%` }} />
      ))}
    </div>
  );
}

export function EmptyState({ title, text, icon = 'agents' }: { title: string; text?: string; icon?: IconName }) {
  return (
    <div className="empty-state">
      <div className="empty-orb" aria-hidden="true">
        <Icon name={icon} size={26} />
      </div>
      <h3>{title}</h3>
      {text && <p>{text}</p>}
    </div>
  );
}

export function NotPermitted({ permission }: { permission?: string }) {
  return (
    <EmptyState
      icon="shield"
      title="Not permitted"
      text={
        permission
          ? `Your role does not include the "${permission}" permission. Ask a platform administrator for access.`
          : 'Your role does not include access to this area.'
      }
    />
  );
}

/** Shows an error with the trace id so an operator can correlate it. */
export function ErrorBanner({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  if (!error) return null;
  return (
    <div className="banner banner-bad" role="alert">
      <span className="banner-text">{formatApiError(error)}</span>
      {onRetry && (
        <button type="button" className="btn btn-ghost btn-sm" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function UntrustedLabel() {
  return (
    <span className="untrusted-label" title="Model or document output. Rendered as plain text.">
      untrusted content
    </span>
  );
}

// ---------- Toasts ----------

type Tone = 'good' | 'bad' | 'info';
interface Toast {
  id: number;
  message: string;
  tone: Tone;
}

const ToastContext = createContext<(message: string, tone?: Tone) => void>(() => undefined);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const nextId = useRef(1);
  const timers = useRef<Set<number>>(new Set());

  // Clear pending dismiss timers on unmount so none fires after the tree is gone.
  useEffect(() => {
    const pending = timers.current;
    return () => {
      pending.forEach((handle) => window.clearTimeout(handle));
      pending.clear();
    };
  }, []);

  const push = useCallback((message: string, tone: Tone = 'info') => {
    const id = nextId.current++;
    setToasts((prev) => [...prev, { id, message, tone }]);
    const handle = window.setTimeout(() => {
      timers.current.delete(handle);
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4200);
    timers.current.add(handle);
  }, []);

  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="toast-stack" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast toast-${t.tone}`}>
            {t.message}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): (message: string, tone?: Tone) => void {
  return useContext(ToastContext);
}

// ---------- Modal ----------

export function Modal({
  open,
  title,
  onClose,
  children,
  footer,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
        <div className="modal-head">
          <h2 id="modal-title">{title}</h2>
          <button type="button" className="btn btn-ghost btn-icon" onClick={onClose} aria-label="Close dialog">
            <Icon name="x" />
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

// ---------- Tabs ----------

export function TabBar<T extends string>({
  tabs,
  active,
  onChange,
  label,
}: {
  tabs: { id: T; label: string }[];
  active: T;
  onChange: (id: T) => void;
  label: string;
}) {
  return (
    <div className="tabbar" role="tablist" aria-label={label}>
      {tabs.map((t) => (
        <button
          key={t.id}
          type="button"
          role="tab"
          aria-selected={active === t.id}
          className={`tab ${active === t.id ? 'tab-active' : ''}`}
          onClick={() => onChange(t.id)}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

// ---------- Numbers and charts ----------

function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
}

/** Animates a number from 0 to value. Renders the final value immediately under reduced motion. */
export function CountUp({
  value,
  format = (n: number) => Math.round(n).toLocaleString(),
  duration = 900,
}: {
  value: number;
  format?: (n: number) => string;
  duration?: number;
}) {
  const [shown, setShown] = useState(prefersReducedMotion() ? value : 0);

  useEffect(() => {
    if (prefersReducedMotion()) {
      setShown(value);
      return;
    }
    let frame = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      setShown(value * eased);
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [value, duration]);

  return <span className="count-up">{format(shown)}</span>;
}

/** Inline SVG sparkline with a soft area fill. */
export function Sparkline({ values, label, height = 70 }: { values: number[]; label: string; height?: number }) {
  const width = 320;
  if (values.length === 0) return <EmptyState title="No activity yet" />;
  const max = Math.max(1, ...values);
  const step = values.length > 1 ? width / (values.length - 1) : width;
  const points = values.map((v, i) => [i * step, height - 6 - (v / max) * (height - 14)] as const);
  const line = points.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
  const area = `${line} L${width},${height} L0,${height} Z`;
  return (
    <svg className="sparkline" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label} preserveAspectRatio="none">
      <defs>
        <linearGradient id="spark-grad" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor="var(--accent)" stopOpacity="0.35" />
          <stop offset="100%" stopColor="var(--accent)" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={area} fill="url(#spark-grad)" className="spark-area" />
      <path d={line} fill="none" stroke="var(--accent)" strokeWidth={2} className="spark-line" pathLength={1} />
      {points.map(([x, y], i) => (
        <circle key={i} cx={x} cy={y} r={2.5} fill="var(--accent)" className="spark-dot" style={{ animationDelay: `${i * 60}ms` }}>
          <title>{`${values[i]}`}</title>
        </circle>
      ))}
    </svg>
  );
}

/** Horizontal bar that grows from 0 to its width on mount. */
export function BarRow({
  label,
  value,
  max,
  display,
  tone = 'accent',
}: {
  label: string;
  value: number;
  max: number;
  display: string;
  tone?: 'accent' | 'good' | 'warn' | 'bad';
}) {
  const pct = max <= 0 ? 0 : Math.min(100, Math.max(0, (value / max) * 100));
  return (
    <div className="bar-row">
      <div className="bar-label">
        <span>{label}</span>
        <span className="bar-value">{display}</span>
      </div>
      <div className="bar-track" role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(pct)}>
        <div className={`bar-fill bar-${tone}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function LoadMore({ onClick, loading, visible }: { onClick: () => void; loading: boolean; visible: boolean }) {
  if (!visible) return null;
  return (
    <div className="load-more">
      <button type="button" className="btn btn-ghost" onClick={onClick} disabled={loading}>
        {loading ? 'Loading...' : 'Load more'}
      </button>
    </div>
  );
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <span className="spinner" role="status" aria-label={label}>
      <span className="sr-only">{label}</span>
    </span>
  );
}

export function Json({ value }: { value: unknown }) {
  // Rendered as text inside <pre>; React escapes everything, so model output never becomes markup.
  return <pre className="code-block">{JSON.stringify(value, null, 2)}</pre>;
}
