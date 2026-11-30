'use client';

import { useState } from 'react';
import Script from 'next/script';

export default function AtlasClient({ kind, markup, source, script }) {
  const [ready, setReady] = useState(!source);
  return <>
    <div style={{ display: 'contents' }} dangerouslySetInnerHTML={{ __html: markup }} />
    {source && <Script id={kind + '-dependency'} src={source} strategy="afterInteractive" onReady={() => setReady(true)} />}
    {ready && <Script id={kind + '-engine'} strategy="afterInteractive" dangerouslySetInnerHTML={{ __html: script }} />}
  </>;
}
