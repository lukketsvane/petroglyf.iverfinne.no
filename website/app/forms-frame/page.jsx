import Atlas from '../atlas';

export const metadata = { title: 'Petroglyf | Form Explorer', robots: { index: false } };

// Embedded by the map shell; the shell renders this route without its tab row.
export default function Page() {
  return <Atlas kind="forms" />;
}
