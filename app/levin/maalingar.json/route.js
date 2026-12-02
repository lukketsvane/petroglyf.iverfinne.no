import kalnes from '../../../research/results/levin-kalnes.json';
import bohuslan from '../../../research/results/levin-panel-memory.json';

export const dynamic = 'force-static';

export function GET() {
  return Response.json({kalnes, bohuslan});
}
