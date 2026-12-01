import Atlas from './atlas';
import Shell from './shell';
import './shell.css';

export const metadata = { title: 'Petroglyf | Rock Art Atlas', appleWebApp: { capable: true, statusBarStyle: 'black-translucent' }, formatDetection: { telephone: false } };
// A native-feeling app frame: exactly one screen, no page zoom, colours behind the status bar.
export const viewport = {
  width: 'device-width', initialScale: 1, maximumScale: 1, minimumScale: 1, userScalable: false, viewportFit: 'cover',
  themeColor: [{ media: '(prefers-color-scheme: light)', color: '#f7f7f5' }, { media: '(prefers-color-scheme: dark)', color: '#181c1e' }],
};

export default function RootLayout({ children }) {
  return <html lang="en"><body><Shell atlas={<Atlas kind="map" />}>{children}</Shell></body></html>;
}
