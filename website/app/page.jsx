import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {gunzipSync} from 'node:zlib';
import FrontDoor from './front/front-door';

// The map lives in the persistent shell (app/shell.jsx) so it survives view changes; this is the drawing pad in front of it.
export default function Page() {
  const {total, countries, items} = JSON.parse(gunzipSync(readFileSync(join(process.cwd(), 'public', 'vector-data', 'metadata.json.gz'))));
  const counts = new Map();
  for (const item of Object.values(items)) if (/^[A-Z]{2}$/.test(countries[item[0]])) counts.set(countries[item[0]], (counts.get(countries[item[0]]) || 0) + 1);
  return <FrontDoor total={total} countries={counts.size} largest={[...counts].sort((a, b) => b[1] - a[1])[0]}/>;
}
