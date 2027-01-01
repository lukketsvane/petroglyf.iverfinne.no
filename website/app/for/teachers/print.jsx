'use client';

export default function Print({children}) {
  return <button className="wa-go te-print" type="button" onClick={() => window.print()}>{children}</button>;
}
