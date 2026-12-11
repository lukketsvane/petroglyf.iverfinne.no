import { readFile, readdir } from 'node:fs/promises';
import { join } from 'node:path';

export const dynamic = 'force-static';
export const dynamicParams = false;
const directory = join(process.cwd(), 'atlas');
const isAsset = name => /^(figures|best-figures|outline|sites|register|global-sites|excluded-figures|review-figures|shape-metrics|forms-lite|scenes|thumbs-\d+)\.json$/.test(name);

export async function generateStaticParams() {
  return (await readdir(directory)).filter(isAsset).map(asset => ({ asset }));
}

export async function GET(_, { params }) {
  const { asset } = await params;
  if (!isAsset(asset)) return new Response(null, { status: 404 });
  return new Response(await readFile(join(directory, asset)), {
    headers: { 'Content-Type': 'application/json; charset=utf-8' }
  });
}
