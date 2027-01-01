import {Fragment} from 'react';
import Link from 'next/link';
import {READERS} from './readers';

// One sentence with a link for each kind of reader.
export default function Ways({here, className}) {
  const others = READERS.filter(([slug]) => slug !== here);
  return <p className={className}>Petroglyf for {others.map(([slug, name], i) => <Fragment key={slug}>
    {i === 0 ? '' : i === others.length - 1 ? ' and ' : ', '}<Link href={`/for/${slug}/`} prefetch={false}>{name}</Link>
  </Fragment>)}.{here !== 'about' && <> <Link href="/about/" prefetch={false}>Who made it, and how far to trust it</Link></>}</p>;
}
