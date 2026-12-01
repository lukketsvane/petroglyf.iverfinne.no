'use client';

import { useEffect, useMemo, useState } from 'react';

const labels = ['unclassified', 'human', 'boat', 'animal', 'symbol'];
const get = name => fetch('/' + name).then(r => {
  if (!r.ok) throw Error(name + ': ' + r.status);
  return r.json();
});
const number = new Intl.NumberFormat('en-GB');

export default function SceneExplorer() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [sceneId, setSceneId] = useState('');
  const [selected, setSelected] = useState(null);
  const [mode, setMode] = useState('composition');
  useEffect(() => {
    let alive = true;
    Promise.all([get('scenes.json'), get('figures.json'), get('review-figures.json'), ...Array.from({ length: 8 }, (_, i) => get('thumbs-' + i + '.json'))])
      .then(([index, figures, review, ...parts]) => {
        if (!alive) return;
        const paths = parts.flat();
        if (paths.length !== figures.rows.length) throw Error('Dataset length mismatch');
        const params = new URLSearchParams(location.search);
        const figure = params.get('figure');
        const target = figure ? figures.rows.findIndex(r => r[17] === figure) : -1;
        const scene = index.scenes.find(s => s.id === params.get('scene')) ||
          index.scenes.find(s => s.members.some(m => m[0] === target)) || index.scenes[0];
        setData({ index, figures, review, paths });
        setSceneId(scene.id);
        if (target >= 0 && scene.members.some(m => m[0] === target)) setSelected(target);
      }).catch(e => { if (alive) setError(e.message); });
    return () => { alive = false; };
  }, []);
  const scenes = useMemo(() => {
    const q = query.trim().toLowerCase();
    return data?.index.scenes.filter(s => !q || [s.site, s.country, s.source_id].some(v => (v || '').toLowerCase().includes(q))) || [];
  }, [data, query]);
  const scene = data?.index.scenes.find(s => s.id === sceneId);
  const family = i => Object.hasOwn(data.review, data.figures.rows[i][17]) ? 0 : data.figures.rows[i][6];
  const selectScene = s => {
    setSceneId(s.id);
    setSelected(null);
    const u = new URL(location.href);
    u.searchParams.delete('figure');
    u.searchParams.set('scene', s.id);
    history.replaceState(null, '', u);
  };
  if (error) return <main className="scene-loading">Scene data could not be loaded: {error} <a href="/">Return to map</a></main>;
  if (!scene) return <main className="scene-loading">Loading source compositions...</main>;
  return <main className="scene-shell">
    <header className="scene-header">
      <nav aria-label="Atlas views"><a href="/">map</a><a href="/view/">forms</a><span aria-current="page">scenes</span></nav>
      <div className="scene-total">{number.format(data.index.scenes.length)} source compositions</div>
    </header>
    <div className="scene-layout">
      <aside className="scene-list">
        <label htmlFor="scene-search">Find a source composition</label>
        <input id="scene-search" value={query} onChange={e => setQuery(e.target.value)} placeholder="Site, country or source ID" />
        <div className="scene-list-scroll">
          {scenes.map(s => <button key={s.id} aria-pressed={s.id === scene.id} onClick={() => selectScene(s)}>
            <span>{s.site}</span><small>{s.country} · {s.members.length} regions · {s.source_id}</small>
          </button>)}
          {!scenes.length && <p>No matching sources</p>}
        </div>
      </aside>
      <section className="scene-workspace">
        <div className="scene-context">
          <div><h1>{scene.site}</h1><p>{scene.country} · {scene.source_id} · {scene.members.length} traced regions</p><p>Partial source reconstruction · original image orientation</p></div>
          <div className="scene-mode" aria-label="Display mode">
            <button aria-pressed={mode === 'composition'} onClick={() => setMode('composition')}>composition</button>
            <button aria-pressed={mode === 'elements'} onClick={() => setMode('elements')}>elements</button>
          </div>
        </div>
        {mode === 'composition' ? <div className="scene-canvas">
          <svg id="source-composition" viewBox={`0 0 ${scene.width} ${scene.height}`} role="img" aria-label="Source composition in recorded image coordinates">
            {scene.members.map(([i, scale, x, y]) => <path key={i} data-element={data.figures.rows[i][17]}
              d={data.paths[i]} transform={`matrix(${scale} 0 0 ${scale} ${x} ${y})`} fillRule="evenodd"
              className={`scene-path family-${family(i)} ${selected === null || selected === i ? '' : 'muted'}`}
              onClick={() => setSelected(selected === i ? null : i)} />)}
          </svg>
        </div> : <div className="scene-element-grid" aria-label="Individual source elements">
          {scene.members.map(([i]) => <button key={i} data-element={data.figures.rows[i][17]} aria-label={labels[family(i)] + ' tracing'} aria-pressed={selected === i} onClick={() => setSelected(selected === i ? null : i)}>
            <svg viewBox="0 0 100 100"><path d={data.paths[i]} fillRule="evenodd" className={'scene-path family-' + family(i)} /></svg>
          </button>)}
        </div>}
        <footer className="scene-footer">
          <span>{selected === null ? 'Select an element to isolate it.' : labels[family(selected)] + ' · ' + data.figures.rows[selected][17]}</span>
          {selected !== null && <button onClick={() => setSelected(null)}>clear selection</button>}
          {scene.source_url && /^https?:\/\//.test(scene.source_url) && <a href={scene.source_url} target="_blank" rel="noreferrer">source record ↗</a>}
        </footer>
      </section>
    </div>
  </main>;
}
