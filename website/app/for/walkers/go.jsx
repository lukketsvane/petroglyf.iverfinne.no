'use client';

import Link from 'next/link';
import {MEMORY} from '../../front/front.mjs';

// To the places near the visitor in one press. An address with ?register opens the map without the stone in front of it.
// When the map is ready its own button is pressed, so the position is asked for and used there and nowhere else.
const near = () => {
  const end = Date.now() + 30000;
  const wait = setInterval(() => {
    const ready = document.documentElement.dataset.view === 'map' && window.petroglyfAtlas?.ready;
    if (ready) document.getElementById('nearMe').click();
    if (ready || Date.now() > end) clearInterval(wait);
  }, 100);
};
export const Near = ({children}) => <Link className="wa-go" href="/?register=" prefetch={false} onNavigate={near}>
  <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="6.2"/><circle cx="12" cy="12" r="1.2"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3"/></svg>
  {children}
</Link>;

// To the stone on the front page, also for those who have closed it before.
const open = () => { try { localStorage.setItem(MEMORY, 'open'); } catch {} };
export const Stone = ({children, className}) => <Link className={className} href="/" prefetch={false} onClick={open}>{children}</Link>;
