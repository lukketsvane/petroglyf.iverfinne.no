import engelstrup from '../../../research/results/levin-engelstrup.json';
import kalnes from '../../../research/results/levin-kalnes.json';
import bohuslan from '../../../research/results/levin-panel-memory.json';
import revisionGeometry from '../../../research/results/levin-revision-geometry.json';
import gap from '../../../research/results/levin-gap.json';
import specificity from '../../../research/results/levin-specificity.json';
import transfer from '../../../research/results/levin-transfer.json';
import registratorpar from '../../../research/results/levin-registratorpar.json';

export const dynamic = 'force-static';

export function GET() {
  return Response.json({kalnes, bohuslan, revisionGeometry, engelstrup, gap, specificity, transfer, registratorpar});
}
