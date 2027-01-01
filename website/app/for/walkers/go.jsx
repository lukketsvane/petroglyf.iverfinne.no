'use client';

import Link from 'next/link';
import {MEMORY} from '../../front/front.mjs';

// To the map in one press. An address with ?register opens it without the stone in front, and something is done there when it is ready.
const onMap = then => () => {
  const end = Date.now() + 30000;
  const wait = setInterval(() => {
    const ready = document.documentElement.dataset.view === 'map' && window.petroglyfAtlas?.ready;
    if (ready) then();
    if (ready || Date.now() > end) clearInterval(wait);
  }, 100);
};
// The map's own button is pressed, so the position is asked for and used there and nowhere else.
const near = onMap(() => document.getElementById('nearMe').click());
export const Near = ({children}) => <Link className="wa-go" href="/?register=" prefetch={false} onNavigate={near}>
  <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="6.2"/><circle cx="12" cy="12" r="1.2"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3"/></svg>
  {children}
</Link>;

// For who is somewhere else, or does not want to say where: the name of a town does as well.
const town = onMap(() => document.getElementById('placeQuery').focus());
export const Town = ({children}) => <Link href="/?register=" prefetch={false} onNavigate={town}>{children}</Link>;

// To the stone on the front page, also for those who have closed it before.
const open = () => { try { localStorage.setItem(MEMORY, 'open'); } catch {} };
export const Stone = ({children, className}) => <Link className={className} href="/" prefetch={false} onClick={open}>{children}</Link>;
