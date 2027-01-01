import {pdf, PDF} from '../sheet';

// The sheet for the class as a PDF, made at every build.
export const dynamic = 'force-static';
export const dynamicParams = false;
export const generateStaticParams = () => [{file: PDF}];
export const GET = () => new Response(pdf());
