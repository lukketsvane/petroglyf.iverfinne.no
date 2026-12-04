import engelstrup from '../../../../database/research/results/levin-engelstrup.json';
import kalnes from '../../../../database/research/results/levin-kalnes.json';
import bohuslan from '../../../../database/research/results/levin-panel-memory.json';
import revisionGeometry from '../../../../database/research/results/levin-revision-geometry.json';
import gap from '../../../../database/research/results/levin-gap.json';
import specificity from '../../../../database/research/results/levin-specificity.json';
import transfer from '../../../../database/research/results/levin-transfer.json';
import registratorpar from '../../../../database/research/results/levin-registratorpar.json';

export const dynamic = 'force-static';

export function GET() {
  return Response.json({kalnes, bohuslan, revisionGeometry, engelstrup, gap, specificity, transfer, registratorpar});
}
