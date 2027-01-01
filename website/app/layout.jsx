import Atlas from './atlas';
import {pageMeta} from './share.mjs';
import Shell from './shell';
import {SITE, TITLE} from './site.mjs';
import './shell.css';

export const metadata = {
  metadataBase: new URL(SITE),
  ...pageMeta(TITLE, 'Draw something and see where people carved it. More than 100,000 drawings of rock carvings and paintings, free to search, with their places on a map.', 'home'),
  appleWebApp: { capable: true },
  formatDetection: { telephone: false },
};
// A native-feeling app frame: exactly one screen, colours behind the status bar.
export const viewport = {
  width: 'device-width', initialScale: 1, viewportFit: 'cover',
  colorScheme: 'light dark',
  themeColor: [
    { media: '(prefers-color-scheme: light)', color: '#f9f8f5' },
    { media: '(prefers-color-scheme: dark)', color: '#0c0d0e' },
  ],
};

export default function RootLayout({ children }) {
  return <html lang="en" suppressHydrationWarning><body><Shell atlas={<Atlas kind="map" />}>{children}</Shell></body></html>;
}
