import Atlas from './atlas';
import Shell from './shell';
import './shell.css';

export const metadata = { title: 'Petroglyf | Rock Art Atlas' };
export const viewport = { width: 'device-width', initialScale: 1, viewportFit: 'cover' };

export default function RootLayout({ children }) {
  return <html lang="en"><body><Shell atlas={<Atlas kind="map" />}>{children}</Shell></body></html>;
}
