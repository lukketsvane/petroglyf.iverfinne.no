import Atlas from './atlas';
import Shell from './shell';
import './shell.css';

const description = 'An atlas of rock-art forms, their archaeological contexts, vector reconstructions and morphological research.';
export const metadata = {
  metadataBase: new URL('https://petroglyf.iverfinne.no'),
  title: 'Petroglyf | Rock Art Atlas',
  description,
  openGraph: {
    type: 'website',
    siteName: 'Petroglyf',
    title: 'Petroglyf | Rock Art Atlas',
    description,
    images: [{ url: '/icons/icon-512.png', width: 512, height: 512, alt: 'Petroglyf' }],
  },
  twitter: {
    card: 'summary',
    title: 'Petroglyf | Rock Art Atlas',
    description,
    images: ['/icons/icon-512.png'],
  },
  appleWebApp: { capable: true, statusBarStyle: 'black-translucent' },
  formatDetection: { telephone: false },
};
// A native-feeling app frame: exactly one screen, no page zoom, colours behind the status bar.
export const viewport = {
  width: 'device-width', initialScale: 1, maximumScale: 1, minimumScale: 1, userScalable: false, viewportFit: 'cover',
  themeColor: [{ media: '(prefers-color-scheme: light)', color: '#f7f7f5' }, { media: '(prefers-color-scheme: dark)', color: '#181c1e' }],
};

export default function RootLayout({ children }) {
  return <html lang="en"><body><Shell atlas={<Atlas kind="map" />}>{children}</Shell></body></html>;
}
