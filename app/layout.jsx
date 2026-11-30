export const metadata = { title: 'Petroglyf | Rock Art Atlas' };
export const viewport = { width: 'device-width', initialScale: 1, viewportFit: 'cover' };

export default function RootLayout({ children }) {
  return <html lang="en"><body>{children}</body></html>;
}
