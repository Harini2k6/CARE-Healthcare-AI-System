import { useEffect, useState } from 'react';
import { Link, NavLink } from 'react-router-dom';

import { getHealth } from '../../api/careApi.js';
import { useApi } from '../../lib/useApi.js';

/**
 * The shared top bar from the Stitch pages. The markup and classes are identical to the
 * Stitch header.
 *
 * Stitch repeated this header on every page and marked the active link by hand. Here it is
 * one component, and NavLink marks the active page. The notification and profile popovers
 * from care_dashboard are now React state.
 */
const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: 'home', end: true },
  { to: '/manual-entry', label: 'Manual Entry', icon: 'edit_note' },
  { to: '/models', label: 'Models', icon: 'layers' },
  { to: '/history', label: 'History', icon: 'history' },
];

const ACTIVE = 'clay-btn-primary text-light-on-primary rounded-full px-3 sm:px-5 py-2.5 flex flex-1 lg:flex-none min-w-0 items-center justify-center gap-1.5 sm:gap-2 font-headline text-label-lg whitespace-nowrap transition-transform duration-state-change ease-state-change';
const INACTIVE = 'text-light-on-surface-variant hover:text-light-primary hover:bg-light-surface-container-low rounded-full px-3 sm:px-5 py-2.5 flex flex-1 lg:flex-none min-w-0 items-center justify-center gap-1.5 sm:gap-2 font-headline text-label-lg whitespace-nowrap transition-colors duration-state-change ease-state-change';
const FILLED = { fontVariationSettings: "'FILL' 1" };

export default function TopNav() {
  const [open, setOpen] = useState(null);   // null | 'notifications' | 'profile'
  const health = useApi(getHealth);
  const online = health.data?.status === 'ok';

  // A click anywhere else closes the popovers, as in the Stitch script.
  useEffect(() => {
    const close = () => setOpen(null);
    document.addEventListener('click', close);
    return () => document.removeEventListener('click', close);
  }, []);

  const toggle = (which) => (e) => {
    e.stopPropagation();
    setOpen((cur) => (cur === which ? null : which));
  };

  return (
    <header className="w-full max-w-[1360px] mx-auto px-3 sm:px-6 pt-4 sm:pt-5 pb-2 relative z-30">
      <div className="flex flex-wrap items-center justify-between gap-3 sm:gap-4">
        {/* Left: Brand Pill */}
        <Link to="/" className="clay-nav-pill bg-light-surface rounded-full px-3 sm:px-4 py-2 sm:py-2.5 flex items-center gap-3 min-w-0 transition-transform duration-state-change ease-state-change hover:-translate-y-0.5">
          <div className="w-10 h-10 rounded-full bg-light-secondary-container flex items-center justify-center shrink-0">
            <span className="material-symbols-outlined text-light-primary text-[22px]" style={FILLED} aria-hidden="true">favorite</span>
          </div>
          <div className="flex flex-col min-w-0">
            <span className="font-headline text-title-md text-light-on-surface leading-tight" data-design-text-token="title-md">CARE</span>
            <span className="hidden sm:block font-body text-body-sm text-light-on-surface-variant leading-tight" data-design-text-token="body-sm">Post-Partum Anemia Prediction</span>
          </div>
        </Link>

        {/* Center: Primary Navigation */}
        <nav aria-label="Primary Navigation" className="clay-nav-pill bg-light-surface rounded-full p-1.5 flex items-center gap-1 order-3 lg:order-2 w-full lg:w-auto justify-between lg:justify-center min-w-0">
          {NAV_ITEMS.map((item) => (
            <NavLink key={item.to} to={item.to} aria-label={item.label} title={item.label} end={item.end} className={({ isActive }) => (isActive ? ACTIVE : INACTIVE)}>
              {({ isActive }) => (
                <>
                  <span className="material-symbols-outlined text-[18px]" style={isActive ? FILLED : undefined} aria-hidden="true">{item.icon}</span>
                  <span data-design-text-token="label-lg" className="hidden min-[420px]:inline">{item.label}</span>
                </>
              )}
            </NavLink>
          ))}
        </nav>

        {/* Right: Notification & User Profile */}
        <div className="flex items-center gap-3 order-2 lg:order-3 relative">
          <button data-component-id="button-icon" data-component-type="button" data-component-variant="icon" type="button" aria-label="Notifications" aria-expanded={open === 'notifications'} onClick={toggle('notifications')} className="clay-btn-secondary relative w-11 h-11 rounded-full bg-light-surface text-light-on-surface inline-flex items-center justify-center transition-transform duration-state-change ease-state-change focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-light-primary">
            <span className="material-symbols-outlined text-[20px]" aria-hidden="true">notifications</span>
            <span data-component-id="badge-dot" data-component-type="badge" data-component-variant="dot" role="status" aria-label={health.loading ? 'Checking backend' : online ? 'Backend online' : 'Backend offline'} className={`w-2.5 h-2.5 rounded-full absolute top-2.5 right-2.5 ${health.loading ? 'bg-light-outline' : online ? 'bg-success' : 'bg-light-error'}`}></span>
          </button>

          <button data-component-id="button-icon" data-component-type="button" data-component-variant="icon" type="button" aria-label="Clinician profile" aria-expanded={open === 'profile'} onClick={toggle('profile')} className="clay-btn-secondary w-11 h-11 rounded-full bg-light-surface text-light-primary inline-flex items-center justify-center transition-transform duration-state-change ease-state-change focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-light-primary">
            <span className="material-symbols-outlined text-[22px]" style={FILLED} aria-hidden="true">person</span>
          </button>

          {/* Notification Popover */}
          <div onClick={(e) => e.stopPropagation()} className={`${open === 'notifications' ? '' : 'hidden '}absolute right-0 sm:right-14 top-14 w-[min(18rem,calc(100vw-1.5rem))] clay-card bg-light-surface rounded-xl p-4 z-40`}>
            <div className="flex items-center justify-between mb-2">
              <span className="font-headline text-label-lg text-light-on-surface" data-design-text-token="label-lg">System Notifications</span>
              <span className={`font-body text-body-sm ${online ? 'text-success' : 'text-light-error'}`} data-design-text-token="body-sm">
                {health.loading ? 'Checking…' : online ? 'Online' : 'Offline'}
              </span>
            </div>
            {online ? (
              <p className="font-body text-body-sm text-light-on-surface-variant text-pretty" data-design-text-token="body-sm">
                Backend v{health.data.version} · {health.data.n_models_loaded} models loaded. Enter a patient's measurements to begin.
              </p>
            ) : (
              <p className="font-body text-body-sm text-light-on-surface-variant text-pretty" data-design-text-token="body-sm">
                {health.loading ? 'Contacting the CARE backend…' : (health.error?.message ?? 'The backend did not report status ok.')}{' '}
                {!health.loading && <button type="button" className="text-light-primary underline" onClick={health.reload}>Retry</button>}
              </p>
            )}
          </div>

          {/* Profile Popover */}
          <div onClick={(e) => e.stopPropagation()} className={`${open === 'profile' ? '' : 'hidden '}absolute right-0 top-14 w-[min(16rem,calc(100vw-1.5rem))] clay-card bg-light-surface rounded-xl p-4 z-40`}>
            <div className="flex items-center gap-3 mb-2">
              <div className="w-9 h-9 rounded-full bg-light-secondary-container text-light-primary flex items-center justify-center">
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">clinical_notes</span>
              </div>
              <div>
                <p className="font-headline text-label-lg text-light-on-surface" data-design-text-token="label-lg">Clinical Researcher</p>
                <p className="font-body text-body-sm text-light-on-surface-variant" data-design-text-token="body-sm">CARE Workspace</p>
              </div>
            </div>
            <p className="font-body text-body-sm text-light-on-surface-variant" data-design-text-token="body-sm">
              Session connected for frontend screening workflow.
            </p>
          </div>
        </div>
      </div>
    </header>
  );
}
