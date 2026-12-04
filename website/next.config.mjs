import { fileURLToPath } from 'node:url';

export default {
  turbopack: { root: fileURLToPath(new URL('..', import.meta.url)) },
  output: 'export',
  trailingSlash: true,
  devIndicators: false,
  compress: false,
};
