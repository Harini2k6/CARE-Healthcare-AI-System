/** Loading, error and empty states shared by every data view (Stitch History-page patterns). */

export function LoadingState({ label = 'Loading from the CARE backend…', className = '' }) {
  return (
    <div role="status" aria-live="polite" className={`clay-inset bg-light-surface-container-low rounded-xl p-6 flex flex-col items-center justify-center gap-3 text-center ${className}`}>
      <span className="material-symbols-outlined text-light-primary text-[30px] animate-spin" aria-hidden="true">sync</span>
      <p className="font-body text-body-md text-light-on-surface-variant">{label}</p>
    </div>
  );
}

export function SkeletonBlock({ className = 'h-40' }) {
  return <div aria-hidden="true" className={`rounded-xl bg-light-surface-container animate-pulse ${className}`} />;
}

export function ErrorState({ title = 'Unable to load data', error, onRetry, className = '' }) {
  const backendDown = error?.status === 0;
  return (
    <div role="alert" className={`clay-card bg-light-error-container text-light-on-error-container rounded-xl p-5 flex flex-wrap items-center justify-between gap-4 ${className}`}>
      <div className="flex items-start gap-3 min-w-0">
        <span className="material-symbols-outlined text-[24px] shrink-0" aria-hidden="true">error</span>
        <div className="min-w-0">
          <p className="font-headline text-title-md">{title}</p>
          <p className="font-body text-body-sm text-pretty">{error?.message ?? 'Something went wrong.'}</p>
          {backendDown && (
            <p className="font-mono text-mono-sm mt-1 break-all">cd C:\CARE\backend; python -m uvicorn app.main:app --host 127.0.0.1 --port 8000</p>
          )}
        </div>
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className="clay-btn-secondary bg-light-surface text-light-on-surface rounded-full px-5 py-2 font-headline text-label-lg">
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({ icon = 'inbox', title, children, className = '' }) {
  return (
    <div className={`clay-inset bg-light-surface-container-low rounded-xl p-6 flex flex-col items-center justify-center gap-2 text-center ${className}`}>
      <span className="material-symbols-outlined text-light-primary/70 text-[30px]" aria-hidden="true">{icon}</span>
      {title && <p className="font-headline text-label-lg text-light-on-surface">{title}</p>}
      {children && <div className="font-body text-body-sm text-light-on-surface-variant text-pretty max-w-md">{children}</div>}
    </div>
  );
}

/** Render loading / error / content for a useApi() result. */
export function AsyncBoundary({ state, title, loading, children }) {
  if (state.loading) return loading ?? <LoadingState />;
  if (state.error) return <ErrorState title={title} error={state.error} onRetry={state.reload} />;
  if (!state.data) return <EmptyState title="No data returned" />;
  return children(state.data);
}
