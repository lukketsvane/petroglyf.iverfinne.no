import {SITE} from './site.mjs';

export const dynamic = 'force-static';

// The pages are for search engines. The data files are large, and a robot that fetches them again and again uses up the site's traffic.
export default function robots() {
  return {rules: {userAgent: '*', allow: '/', disallow: ['/data/', '/vector-data/']}, sitemap: SITE + '/sitemap.xml'};
}
