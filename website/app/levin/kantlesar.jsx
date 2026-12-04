import data from '../../../database/research/results/levin-gap.json';
import KantlesarVal from './kantlesar-val';

function nearestMedian(items, score, key) {
  const ordered = items.map(score).sort((a, b) => a - b);
  const centre = (ordered[Math.floor((ordered.length - 1) / 2)] + ordered[Math.floor(ordered.length / 2)]) / 2;
  const distance = item => Math.round(Math.abs(score(item) - centre) * 1e10);
  return [...items].sort((a, b) => distance(a) - distance(b) || (key(a) < key(b) ? -1 : key(a) > key(b) ? 1 : 0))[0];
}

export default function Kantlesar() {
  const panels = Object.keys(data.folds).sort((a, b) => a.localeCompare(b, 'nn', { numeric: true }));
  const initial = nearestMedian(panels, p => data.folds[p].gain_chord, p => p);
  const examples = panels.map(panel => {
    const fold = data.folds[panel];
    const ship = nearestMedian(fold.ships, s => s.error.chord - s.error.template, s => s.id);
    return { panel, n: fold.n, id: ship.id, y: ship.y_pct, bow: fold.template_pct,
      chordError: ship.error.chord, templateError: ship.error.template };
  });
  return <KantlesarVal examples={examples} initial={initial} x={data.x}/>;
}
