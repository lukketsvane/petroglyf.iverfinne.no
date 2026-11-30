import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import AtlasClient from './atlas-client';

export default function Atlas({ kind }) {
  const file = kind === 'map' ? 'index.html' : 'view/index.html';
  const html = readFileSync(join(process.cwd(), 'Helleristningsatlas', file), 'utf8');
  const style = html.match(/<style>([\s\S]*?)<\/style>/)[1];
  const body = html.match(/<body>([\s\S]*?)<\/body>/)[1];
  const source = body.match(/<script src="([^"]+)"[^>]*>/)?.[1];
  const script = body.match(/<script>([\s\S]*?)<\/script>/)[1];
  const markup = body.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g, '');
  return <>
    <style dangerouslySetInnerHTML={{ __html: style }} />
    <AtlasClient kind={kind} markup={markup} source={source} script={script} />
  </>;
}
