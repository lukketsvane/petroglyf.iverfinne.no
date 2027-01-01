// The red lights that a drawing makes on the world map: one for each group of places, as large as the number of drawings there.
const REACH = 15; // places of one country that are closer than this on the screen share a light

export function lightsOver(map, canvas, labels, countryName) {
  const pen = canvas.getContext('2d'), still = matchMedia('(prefers-reduced-motion: reduce)');
  let places = [], counts = [], lights = [], frame = 0, last = 0;

  // Where the lights should be, and how many drawings each stands for.
  function gather() {
    const groups = [];
    for (const [lat, lon, country, n] of places) {
      const [x, y] = map.at(lat, lon), near = groups.find(g => g.country === country && Math.hypot(g.x - x, g.y - y) < REACH);
      if (!near) { groups.push({x, y, n, country}); continue; }
      near.x += (x - near.x) * n / (near.n + n);
      near.y += (y - near.y) * n / (near.n + n);
      near.n += n;
    }
    return groups;
  }

  function aim(moved) {
    const world = Math.min(1, innerWidth / 1100) * .55 + .45, free = new Set(lights);
    for (const group of gather()) {
      const radius = (1.8 + 1.95 * Math.sqrt(group.n)) * world;
      let light;
      for (const old of free) if (old.country === group.country && (moved || Math.hypot(old.x - group.x, old.y - group.y) < 40) && !light) light = old;
      if (light) free.delete(light); else lights.push(light = {...group, r: 0});
      Object.assign(light, {toX: group.x, toY: group.y, toR: radius, n: group.n});
      if (moved) Object.assign(light, {x: group.x, y: group.y, r: radius});
    }
    for (const light of free) { light.toR = 0; light.n = 0; if (moved) light.r = 0; }
    lights.sort((a, b) => b.toR - a.toR);
    name();
    frame ||= requestAnimationFrame(paint);
  }

  // The names go beside the largest light of their country, where no other name or light of that size is in the way.
  function name() {
    const taken = [], names = [];
    [...labels.children].forEach((label, i) => {
      const light = counts[i] && lights.find(l => l.country === counts[i][0] && l.n);
      label.hidden = !light;
      if (!light) return;
      label.firstChild.textContent = countryName(counts[i][0]) + ' ';
      label.lastChild.textContent = counts[i][1];
      const w = label.offsetWidth, h = label.offsetHeight, {toX: x, toY: y, toR: r} = light;
      const spots = [[x + r + 5, y - h / 2], [x - r - w - 5, y - h / 2], [x - w / 2, y - r - h - 4], [x - w / 2, y + r + 4], [x + r + 5, y - h * 1.4], [x + r + 5, y + h * .4]];
      for (const [left, top] of names) spots.push([left, top + h]);
      const clash = ([left, top]) => left < 2 || left + w > innerWidth - 2 || taken.some(t => left < t[0] + t[2] + 3 && left + w > t[0] - 3 && top < t[1] + t[3] && top + h > t[1]);
      const spot = spots.find(at => !clash(at)) || spots[0];
      names.push(spot);
      taken.push([...spot, w, h]);
      if (!i) taken.push([x - r, y - r, 2 * r, 2 * r]);
      label.style.transform = `translate(${Math.round(spot[0])}px,${Math.round(spot[1])}px)`;
    });
  }

  function paint(now) {
    if (!canvas.isConnected) return;
    const ease = still.matches ? 1 : 1 - Math.exp(-Math.min(64, now - last) / 90), ratio = Math.min(2, devicePixelRatio || 1);
    last = now;
    const width = Math.round(innerWidth * ratio), height = Math.round(innerHeight * ratio);
    if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, {width, height});
    pen.setTransform(ratio, 0, 0, ratio, 0, 0);
    pen.clearRect(0, 0, innerWidth, innerHeight);
    const colour = getComputedStyle(canvas).color, clear = colour.replace('rgb(', 'rgba(').replace(')', ', 0)');
    let moving = false;
    for (const light of lights) {
      light.x += (light.toX - light.x) * ease;
      light.y += (light.toY - light.y) * ease;
      light.r += (light.toR - light.r) * ease;
      if (Math.abs(light.toR - light.r) + Math.abs(light.toX - light.x) + Math.abs(light.toY - light.y) > .2) moving = true;
      const glow = pen.createRadialGradient(light.x, light.y, light.r * .8, light.x, light.y, light.r * 2.1 + 2);
      glow.addColorStop(0, colour); glow.addColorStop(1, clear);
      pen.globalAlpha = .34; pen.fillStyle = glow;
      pen.beginPath(); pen.arc(light.x, light.y, light.r * 2.1 + 2, 0, 7); pen.fill();
      pen.globalAlpha = .84; pen.fillStyle = colour;
      pen.beginPath(); pen.arc(light.x, light.y, light.r, 0, 7); pen.fill();
    }
    lights = lights.filter(light => light.toR || light.r > .3);
    frame = moving ? requestAnimationFrame(paint) : 0;
  }

  const quit = map.onMove(() => aim(true));
  const theme = matchMedia('(prefers-color-scheme: dark)'), repaint = () => { frame ||= requestAnimationFrame(paint); };
  theme.addEventListener('change', repaint);
  return {
    // list: [[latitude, longitude, country, number of drawings]], byCountry: [[country, number of drawings]], most first
    show(list, byCountry) { places = [...list].sort((a, b) => b[3] - a[3]); counts = byCountry; aim(false); },
    stop() { quit(); theme.removeEventListener('change', repaint); cancelAnimationFrame(frame); }
  };
}
