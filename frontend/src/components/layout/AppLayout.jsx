import { Outlet } from 'react-router-dom';

import { DISCLAIMER } from '../../lib/format.js';
import { DisclaimerBanner } from '../ui/Controls.jsx';
import TopNav from './TopNav.jsx';

export { DISCLAIMER };

/**
 * The page shell used by every Stitch page: one wrapper, the shared header, then the page.
 * Stitch used min-h-[1024px] as a stand-in for min-h-screen (its data-stitch-vh note), so this
 * uses min-h-screen.
 *
 * The disclaimer line was added because every CARE output must show it.
 */
export default function AppLayout() {
  return (
    <div className="relative min-h-screen flex flex-col overflow-x-hidden">
      <TopNav />
      <div className="w-full max-w-[1360px] mx-auto px-3 sm:px-6 pt-2">
        <DisclaimerBanner compact />
      </div>
      <Outlet />
      <p className="w-full max-w-[1360px] mx-auto px-4 sm:px-6 pb-5 font-body text-body-sm text-light-on-surface-variant text-center" data-design-text-token="body-sm">
        {DISCLAIMER}
      </p>
    </div>
  );
}
