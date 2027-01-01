import {SITE} from './site.mjs';

export const dynamic = 'force-static';

export default function sitemap() {
  return ['', 'view/', 'reconstructions/', 'catalogue/', 'vectors/', 'research/', 'levin/', 'levin/report/', 'levin/experiment-plan/',
    'levin/light-cone/', 'about/', 'for/archaeologists/', 'for/museums/', 'for/teachers/', 'for/designers/', 'for/data/', 'for/walkers/',
    'for/communities/'].map(path => ({url: SITE + '/' + path}));
}
