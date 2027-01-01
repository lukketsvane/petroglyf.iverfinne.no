'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { MEMORY as FRONT } from './front/front.mjs';
import { TITLE } from './site.mjs';

// One persistent frame for every view: the tab row stays on top and the map
// (with its form explorer) stays mounted, so switching views never reloads data.
const TABS = [
  ['map', '/', 'Map', 'M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16M15 5v16'],
  ['forms', '/view/', 'Forms', 'M3 3h7v7H3zM14 6.5a3.5 3.5 0 1 1 7 0 3.5 3.5 0 0 1-7 0zM6.5 13l4 8h-8zM13 17.5l4.5-4.5 4.5 4.5-4.5 4.5z'],
  ['reconstructions', '/reconstructions/', 'Reconstructions', 'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5'],
  ['catalogue', '/catalogue/', 'Catalogue', 'M3 4h18v16H3zM3 9h18M3 14.5h18M9 9v11'],
  ['vectors', '/vectors/', 'Drawings', 'M4 17C4 9 9 4 17 4M2 17h4v4H2zM17 2h4v4h-4zM10 15l5-5 5 2 2 10-10-2zM16 16l6 6'],
  ['research', '/research/', 'Research', 'M12 6c-3-2-6-2.5-10-2v15c4-.5 7 0 10 2 3-2 6-2.5 10-2V4c-4-.5-7 0-10 2v15'],
  ['about', '/about/', 'About', 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M12 11v5.5M12 7.5v.1'],
];
const MEMORY = 'petroglyf.tabs.v1';
const trim = path => (path || '/').replace(/\/+$/, '') || '/';
const sectionOf = path => {
  const p = trim(path);
  if (p === '/') return 'map';
  if (p === '/view') return 'forms';
  if (p.startsWith('/reconstructions')) return 'reconstructions';
  if (p === '/catalogue') return 'catalogue';
  if (p.startsWith('/vectors')) return 'vectors';
  if (p === '/research' || p === '/levin' || p.startsWith('/levin/')) return 'research';
  if (p === '/about' || p.startsWith('/for/')) return 'about';
  return null;
};
const remembered = () => { try { return JSON.parse(sessionStorage.getItem(MEMORY)) || {}; } catch { return {}; } };

export default function Shell({ atlas, children }) {
  const pathname = usePathname();
  const router = useRouter();
  const section = sectionOf(pathname);
  const frame = trim(pathname) === '/forms-frame';
  const onAtlas = section === 'map' || section === 'forms';
  const [booted, setBooted] = useState(onAtlas);
  const [hrefs, setHrefs] = useState({});

  useEffect(() => { setHrefs(remembered()); }, []);
  useEffect(() => {
    if (onAtlas) {
      setBooted(true);
      document.title = section === 'forms' ? 'Petroglyf | Form Explorer' : TITLE;
    }
    document.documentElement.dataset.view = section || '';
    // The map engine reads this on boot and reacts to later route changes.
    window.petroglyfRoute = { mode: section, search: location.search };
    if (onAtlas) window.petroglyfAtlas?.route(section, location.search);
  }, [section, onAtlas]);
  useEffect(() => {
    const go = e => { const href = e.detail?.href; if (typeof href === 'string' && href.startsWith('/')) router.push(href); };
    addEventListener('petroglyf:navigate', go);
    return () => removeEventListener('petroglyf:navigate', go);
  }, [router]);

  if (frame) return children;

  // Remember where each tab was left, so returning to it resumes there.
  const leave = (e, name) => {
    if (name === section) {
      if (trim(pathname) === trim(TABS.find(([tab]) => tab === name)[1]) || !['research', 'about'].includes(name)) e.preventDefault();
      return;
    }
    if (!section || ['map', 'research', 'about'].includes(section)) return;
    const hasQuery = new URLSearchParams(location.search).has('q');
    const search = section === 'forms' && !hasQuery ? '' : location.search;
    const next = { ...remembered(), [section]: location.pathname + search };
    try { sessionStorage.setItem(MEMORY, JSON.stringify(next)); } catch {}
    setHrefs(next);
  };
  // The name leads to the front page with its drawing pad, also for those who have closed the pad before.
  const home = () => { try { localStorage.setItem(FRONT, 'open'); } catch {} dispatchEvent(new Event('petroglyf:home')); };
  return <>
    {section !== 'forms' && <a className="pg-skip" href="#pg-main">Skip to content</a>}
    <nav className="pg-bar" aria-label="Atlas views">
      <Link className="pg-name" href="/" prefetch={false} onClick={home} title="Front page"><img src="/icons/icon-192.png" width="32" height="32" alt=""/>Petroglyf</Link>
      {TABS.map(([name, href, label, path]) => <Link key={name} href={hrefs[name] || href}
        prefetch={false} onClick={e => leave(e, name)} aria-label={name === 'reconstructions' ? 'Relief reconstructions' : label} title={label}
        aria-current={section === name ? 'page' : undefined}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d={path}/></svg>
        {name === 'reconstructions' ? <><span className="pg-long">{label}</span><span className="pg-short">Relief</span></> : label}
      </Link>)}
    </nav>
    {section === 'forms' && <h1 className="pg-unseen">Forms</h1>}
    <div className="pg-atlas" role={section === 'forms' ? 'main' : undefined} data-active={onAtlas}>{booted && atlas}</div>
    {section === 'map' && children}
    {!onAtlas && <div className="pg-page" id="pg-main" tabIndex={-1}>{children}</div>}
  </>;
}
