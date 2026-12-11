'use client';

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';

// One persistent frame for every view: the tab row stays on top and the map
// (with its form explorer) stays mounted, so switching views never reloads data.
const TABS = [['map', '/'], ['forms', '/view/'], ['reconstructions', '/reconstructions/'], ['catalogue', '/catalogue/'], ['vectors', '/vectors/'], ['research', '/research/']];
const MEMORY = 'petroglyf.tabs.v1';
const trim = path => (path || '/').replace(/\/+$/, '') || '/';
const sectionOf = path => {
  const p = trim(path);
  if (p === '/') return 'map';
  if (p === '/view') return 'forms';
  if (p.startsWith('/reconstructions')) return 'reconstructions';
  if (p === '/catalogue') return 'catalogue';
  if (p.startsWith('/vectors')) return 'vectors';
  if (p === '/research') return 'research';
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
  const last = useRef(section);
  const bar = useRef(null);

  useEffect(() => { setHrefs(remembered()); }, []);
  useEffect(() => {
    const el = bar.current;
    if (!el) return;
    const syncFade = () => {
      el.dataset.moreLeft = el.scrollLeft > 2 ? 'true' : 'false';
      el.dataset.moreRight = el.scrollWidth - el.clientWidth - el.scrollLeft > 2 ? 'true' : 'false';
    };
    syncFade();
    const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(syncFade) : null;
    ro?.observe(el);
    addEventListener('resize', syncFade);
    return () => { ro?.disconnect(); removeEventListener('resize', syncFade); };
  }, []);
  useEffect(() => {
    // iOS Safari ignores user-scalable=no; its proprietary gesture events are the reliable page-zoom stop.
    // Views implement their own pinch through pointer events, which this does not affect.
    const stop = e => e.preventDefault();
    const opts = { passive: false };
    for (const type of ['gesturestart', 'gesturechange', 'gestureend']) document.addEventListener(type, stop, opts);
    return () => { for (const type of ['gesturestart', 'gesturechange', 'gestureend']) document.removeEventListener(type, stop, opts); };
  }, []);
  useEffect(() => {
    if (onAtlas) {
      setBooted(true);
      document.title = section === 'forms' ? 'Petroglyf | Form Explorer' : 'Petroglyf | Rock Art Atlas';
    }
    document.documentElement.dataset.view = section || '';
    // The map engine reads this on boot and reacts to later route changes.
    window.petroglyfRoute = { mode: section, search: location.search };
    if (onAtlas) window.petroglyfAtlas?.route(section, location.search);
    last.current = section;
  }, [section, onAtlas]);
  useEffect(() => {
    const go = e => { const href = e.detail?.href; if (typeof href === 'string' && href.startsWith('/')) router.push(href); };
    addEventListener('petroglyf:navigate', go);
    return () => removeEventListener('petroglyf:navigate', go);
  }, [router]);

  if (frame) return children;

  // Remember where each tab was left, so returning to it resumes there.
  const leave = (e, name) => {
    if (name === section) { e.preventDefault(); return; }
    if (!section || section === 'map') return;
    const hasQuery = new URLSearchParams(location.search).has('q');
    const search = section === 'forms' && !hasQuery ? '' : location.search;
    const next = { ...remembered(), [section]: location.pathname + search };
    try { sessionStorage.setItem(MEMORY, JSON.stringify(next)); } catch {}
    setHrefs(next);
  };
  return <>
    {!onAtlas && <a className="pg-skip" href="#pg-main">Skip to content</a>}
    <nav className="pg-bar" ref={bar} aria-label="Atlas views" onScroll={e => { const el = e.currentTarget; el.dataset.moreLeft = el.scrollLeft > 2 ? 'true' : 'false'; el.dataset.moreRight = el.scrollWidth - el.clientWidth - el.scrollLeft > 2 ? 'true' : 'false'; }}>
      {TABS.map(([name, href]) => <Link key={name} href={hrefs[name] || href} prefetch={false} onClick={e => leave(e, name)}
        aria-current={section === name ? 'page' : undefined}>{name}</Link>)}
    </nav>
    <div className="pg-atlas" data-active={onAtlas}>{booted && atlas}</div>
    {!onAtlas && <div className="pg-page" id="pg-main" tabIndex={-1}>{children}</div>}
  </>;
}
