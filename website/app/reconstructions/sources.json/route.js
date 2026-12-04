import {reconstructionSources} from '../sources';

export const dynamic = 'force-static';

export function GET() {
  return Response.json(reconstructionSources().map(s=>s.source_id));
}
