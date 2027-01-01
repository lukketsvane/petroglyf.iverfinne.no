'use client';

import {useRef, useState} from 'react';

// A text to take along. Where the browser does not let a page copy, the text is marked instead.
export default function Copy({children}) {
  const text = useRef(null);
  const [done, setDone] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(text.current.textContent); setDone(true); } catch { getSelection().selectAllChildren(text.current); }
  };
  return <div className="rd-copy"><p ref={text}>{children}</p><button type="button" onClick={copy}>{done ? 'Copied' : 'Copy'}</button></div>;
}
