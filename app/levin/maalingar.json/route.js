import engelstrup from '../../../research/results/levin-engelstrup.json';
import kalnes from '../../../research/results/levin-kalnes.json';
import bohuslan from '../../../research/results/levin-panel-memory.json';
import revisionGeometry from '../../../research/results/levin-revision-geometry.json';

export const dynamic = 'force-static';

export function GET() {
  return Response.json({kalnes, bohuslan, revisionGeometry, engelstrup});
}
