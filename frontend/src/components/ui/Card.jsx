/**
 * Stitch "card-elevated" pattern: a clay card with an icon badge, a title and an optional
 * subtitle and actions. The classes are taken from the Stitch pages.
 */
export default function Card({ icon, iconTone = 'primary', title, subtitle, actions, children, className = '', as: Tag = 'article', id }) {
  const tone = iconTone === 'warning'
    ? 'bg-warning-container text-on-warning-container'
    : iconTone === 'accent'
      ? 'bg-accent-container text-on-accent-container'
      : 'bg-light-secondary-container text-light-primary';
  return (
    <Tag id={id} data-component-id="card-elevated" className={`clay-card bg-light-surface rounded-xl p-4 sm:p-5 flex flex-col gap-4 min-w-0 ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            {icon && (
              <div className={`w-9 h-9 rounded-md ${tone} flex items-center justify-center shrink-0`}>
                <span className="material-symbols-outlined text-[20px]" aria-hidden="true">{icon}</span>
              </div>
            )}
            <div className="min-w-0">
              <h2 className="font-headline text-title-md text-light-on-surface" data-design-text-token="title-md">{title}</h2>
              {subtitle && <p className="font-body text-body-sm text-light-on-surface-variant text-pretty" data-design-text-token="body-sm">{subtitle}</p>}
            </div>
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      {children}
    </Tag>
  );
}
