export function imageLayouts(text, records) {
  const [header, ...lines] = text.trim().split(/\r?\n/);
  if (header !== 'tracing_id,layout_id,x_px,y_px,width_px,height_px') throw new Error('Unexpected placement header');
  const layouts = new Map();
  const byId = new Map();
  for (const line of lines) {
    const [id, layout, ...coords] = line.split(',');
    const [x, y, width, height] = coords.map(Number);
    if (byId.has(id) || !records.has(id) || !/^[0-9a-f]{32}$/.test(layout) || coords.length !== 4 ||
        !coords.every(v => /^\d+$/.test(v) && Number.isSafeInteger(Number(v))) || !width || !height) {
      throw new Error('Invalid tracing placement');
    }
    if (!layouts.has(layout)) layouts.set(layout, {id: layout, items: []});
    const group = layouts.get(layout);
    group.items.push({id, x, y, width, height, chunk: records.get(id)[3]});
    byId.set(id, group);
  }
  for (const group of layouts.values()) {
    const {items} = group;
    if (items.length < 2) throw new Error('Incomplete image layout');
    const x = Math.min(...items.map(item => item.x));
    const y = Math.min(...items.map(item => item.y));
    const width = Math.max(...items.map(item => item.x + item.width)) - x;
    const height = Math.max(...items.map(item => item.y + item.height)) - y;
    group.viewBox = [x, y, width, height].join(' ');
  }
  return byId;
}

export function layoutMarkup(layout, getGeometry, buildSvgMarkup) {
  const drawings = layout.items.map(({id, chunk, x, y, width, height}) => {
    if (!/^[\w.-]+$/.test(id)) throw new Error('Invalid tracing ID');
    const svg = buildSvgMarkup(getGeometry(id, chunk));
    return svg.replace('<svg ', `<svg id="${id}" x="${x}" y="${y}" width="${width}" height="${height}" `);
  });
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${layout.viewBox}">` +
    '<desc>Selected tracings in source image pixels. One image can include several rocks.</desc>' +
    drawings.join('') + '</svg>';
}
