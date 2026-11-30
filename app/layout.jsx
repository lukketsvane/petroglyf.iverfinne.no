export const metadata = { title: 'Helleristningsatlas' };
export const viewport = { width: 'device-width', initialScale: 1, viewportFit: 'cover' };

export default function RootLayout({ children }) {
  return <html lang="nn"><body>{children}</body></html>;
}
