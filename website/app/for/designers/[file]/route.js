import {zip, ZIP} from '../ten';

// The ten deer to take along, packed at every build.
export const dynamic = 'force-static';
export const dynamicParams = false;
export const generateStaticParams = () => [{file: ZIP}];
export const GET = () => new Response(zip());
