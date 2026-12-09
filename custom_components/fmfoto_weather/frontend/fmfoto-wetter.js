// FMFOTO Weather – Karten im Glow-Stil. Jede Karte der App ist eine eigene Karte: custom:fmfoto-wetter-<name>.
// Die Daten kommen fertig gerechnet von der Integration (WebSocket „fmfoto_weather/subscribe“).
// Ohne Bibliotheken, läuft ab Safari 15 (iPad Air 2).
(() => {
  'use strict';
  if (customElements.get('fmfoto-wetter-jetzt')) return;

  // ---------------------------------------------------------------- Farben und Formate

  const C = {
    good: '#59B233', caution: '#FAC740', bad: '#F0544F', dim: '#8E8E93', orange: '#F5891F', rain: '#6FD6FF',
    blue: '#3B8BFF', snow: '#FFFFFF', feels: '#FF738C', chill: '#998CFF', dew: '#6FD6FF', violet: '#B48CFF',
  };
  const RATING = [C.good, C.caution, C.bad];
  const chance = (v) => (v >= 60 ? C.good : v >= 35 ? C.caution : C.dim);

  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const group = (s) => s.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  const f0 = (v) => { const r = Math.round(v); return r === 0 ? '0' : (r < 0 ? '-' : '') + group(String(Math.abs(r))); };
  const f1 = (v) => { const r = Math.round(v * 10) / 10; return (r === 0 ? 0 : r).toFixed(1).replace('.', ','); };
  const num = (v) => (Math.abs(v - Math.round(v)) < 0.05 ? f0(v) : f1(v));
  const deg = (v) => (v == null ? '–' : f0(v) + '°');
  const pct = (v) => (v == null ? '–' : f0(v) + ' %');
  const ms = (v) => f0(v) + ' m/s';
  const dist = (m) => (m >= 10000 ? f0(m / 1000) + ' km' : m >= 1000 ? f1(m / 1000) + ' km' : f0(m) + ' m');
  const compass = (d) => ['N', 'NO', 'O', 'SO', 'S', 'SW', 'W', 'NW'][Math.round((((d % 360) + 360) % 360) / 45) % 8];

  const fmtCache = {};
  const fmt = (tz, key, options) => {
    const id = tz + key;
    return fmtCache[id] || (fmtCache[id] = new Intl.DateTimeFormat('de-AT', Object.assign({ timeZone: tz }, options)));
  };
  const time = (t, tz) => (t == null ? '–' : fmt(tz, 'hm', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(t * 1000));
  const hour = (t, tz) => time(t, tz).slice(0, 2);
  const wday = (t, tz) => fmt(tz, 'wd', { weekday: 'short' }).format(t * 1000).replace('.', '');
  const date = (t, tz) => fmt(tz, 'd', { year: 'numeric', month: '2-digit', day: '2-digit' }).format(t * 1000);
  const span = (r, tz) => (r ? time(r[0], tz) + '–' + time(r[1], tz) : '–');

  const COND = {
    sunny: ['mdi:weather-sunny', '#FFC94D'], 'clear-night': ['mdi:weather-night', '#C9D6FF'],
    partlycloudy: ['mdi:weather-partly-cloudy', '#FFD98A'], cloudy: ['mdi:weather-cloudy', '#C7CBD1'],
    fog: ['mdi:weather-fog', '#B9C0C8'], rainy: ['mdi:weather-rainy', '#6FD6FF'], pouring: ['mdi:weather-pouring', '#3B9BFF'],
    'snowy-rainy': ['mdi:weather-snowy-rainy', '#BFE9FF'], snowy: ['mdi:weather-snowy', '#FFFFFF'],
    hail: ['mdi:weather-hail', '#BFE9FF'], 'lightning-rainy': ['mdi:weather-lightning-rainy', '#FAC740'],
  };
  const icon = (name, color, cls) => '<ha-icon icon="' + name + '"' + (cls ? ' class="' + cls + '"' : '') + (color ? ' style="color:' + color + '"' : '') + '></ha-icon>';
  const weather = (cond, day, cls) => {
    let c = COND[cond] || ['mdi:help-circle-outline', C.dim];
    if (cond === 'partlycloudy' && day === false) c = ['mdi:weather-night-partly-cloudy', '#C9D6FF'];
    return icon(c[0], c[1], cls);
  };

  // ---------------------------------------------------------------- Bausteine

  const tile = (ic, value, caption, color) => '<div class="tile">' + icon(ic, color) + '<b>' + value + '</b><small>' + caption + '</small></div>';
  const note = (text) => '<p class="note">' + text + '</p>';
  const bar = (title, value, caption) => '<div class="bar"><div><span>' + esc(title) + '</span><small>' + esc(caption || '') + '</small><b style="color:' +
    chance(value) + '">' + value + ' %</b></div><i><em style="width:' + Math.max(2, value) + '%;background:' + chance(value) + ';box-shadow:0 0 10px ' + chance(value) + '88"></em></i></div>';
  const legend = (items) => '<div class="legend">' + items.map((i) => '<span><i style="background:' + i[1] + '"></i>' + i[0] + '</span>').join('') + '</div>';
  const snowLine = (line, elevation) => (line ? '<div class="row">' + icon('mdi:image-filter-hdr', '#fff') + '<div><b>Schneefallgrenze ' +
    line.range + '</b><small>' + line.verdict + ' (' + f0(elevation) + ' m)</small></div></div>' : '');
  const section = (text) => '<h4>' + text + '</h4>';

  // ---------------------------------------------------------------- Diagramme (SVG)

  // Zeitachse: Nächte, Tage und Beschriftung; plot(x, y) zeichnet den Inhalt.
  function timeChart(o) {
    const { w, h, t0, t1, tz } = o;
    const left = o.left == null ? 30 : o.left, right = o.right == null ? 6 : o.right, bottom = 18, top = 6;
    const x = (t) => left + ((t - t0) / (t1 - t0)) * (w - left - right);
    const y = (v) => top + (1 - (v - o.min) / (o.max - o.min)) * (h - top - bottom);
    let s = '<svg class="chart" data-chart="' + o.id + '" width="' + w + '" height="' + h + '" viewBox="0 0 ' + w + ' ' + h + '">';
    (o.nights || []).forEach((n) => {
      const a = Math.max(n[0], t0), b = Math.min(n[1], t1);
      if (a < b) s += '<rect x="' + x(a) + '" y="' + top + '" width="' + (x(b) - x(a)) + '" height="' + (h - top - bottom) + '" fill="rgba(0,0,0,.28)"/>';
    });
    (o.marks || []).forEach((m) => {
      s += '<line x1="' + left + '" x2="' + (w - right) + '" y1="' + y(m.v) + '" y2="' + y(m.v) + '" stroke="rgba(255,255,255,' + (m.strong ? .22 : .07) + ')"' + (m.strong ? ' stroke-dasharray="3 3"' : '') + '/>';
      s += '<text x="' + (left - 5) + '" y="' + (y(m.v) + 3.5) + '" text-anchor="end">' + m.text + '</text>';
      if (m.right) s += '<text x="' + (w - right + 5) + '" y="' + (y(m.v) + 3.5) + '" fill="' + C.rain + '">' + m.right + '</text>';
    });
    // Beschriftung: Mitternacht = Wochentag, sonst Stunde im passenden Abstand
    const perHour = (w - left - right) / ((t1 - t0) / 3600);
    const step = perHour * 3 > 26 ? 3 : perHour * 6 > 26 ? 6 : 12;
    for (let t = Math.ceil(t0 / 3600) * 3600; t <= t1; t += 3600) {
      const hh = +hour(t, tz);
      if (hh % step) continue;
      if (hh === 0 && t > t0) s += '<line x1="' + x(t) + '" x2="' + x(t) + '" y1="' + top + '" y2="' + (h - bottom) + '" stroke="rgba(255,255,255,.14)"/>';
      if (x(t) > left - 2 && x(t) < w - right - 4) s += '<text x="' + x(t) + '" y="' + (h - 5) + '" text-anchor="middle"' + (hh === 0 ? ' class="day"' : '') + '>' + (hh === 0 ? wday(t, tz) : hour(t, tz)) + '</text>';
    }
    s += o.plot(x, y, perHour);
    if (o.now) s += '<line x1="' + x(o.now) + '" x2="' + x(o.now) + '" y1="' + top + '" y2="' + (h - bottom) + '" stroke="' + C.good + '" stroke-dasharray="3 3" opacity=".8"/>';
    s += '<line class="cursor" x1="-9" x2="-9" y1="' + top + '" y2="' + (h - bottom) + '" stroke="#fff" opacity=".75"/></svg>';
    return { svg: s, scale: { left, width: w - left - right, t0, t1 } };
  }

  const line = (points, color, extra) => '<polyline fill="none" stroke="' + color + '" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" ' + (extra || '') + ' points="' +
    points.map((p) => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ') + '"/>';
  const rect = (x, y, w, h, fill, r) => (h > 0 && w > 0 ? '<rect x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + w.toFixed(1) + '" height="' + h.toFixed(1) + '" fill="' + fill + '"' + (r ? ' rx="' + r + '"' : '') + '/>' : '');

  function niceMarks(min, max, text) {
    const raw = (max - min) / 4, step = [1, 2, 5, 10, 20].find((n) => n >= raw) || 20, out = [];
    for (let v = Math.ceil(min / step) * step; v <= max; v += step) out.push({ v, text: text(v) });
    return out;
  }

  // Werte der Stunde unter dem Finger; steht als feste Zeile über dem Diagramm.
  const measure = (id, hint) => '<div class="measure" data-measure="' + id + '" data-hint="' + esc(hint || 'Gedrückt halten und ziehen zum Ablesen') + '">' + (hint || 'Gedrückt halten und ziehen zum Ablesen') + '</div>';
  const values = (t, tz, list) => '<b>' + wday(t, tz) + ' ' + time(t, tz) + '</b>' + list.filter(Boolean).map((v) => '<span><i style="background:' + v[2] + '"></i>' + v[0] + ' <b>' + v[1] + '</b></span>').join('');

  function register(card, id, chart, list, read) {
    card.charts[id] = { scale: chart.scale, list, read };
    return chart.svg;
  }

  // ---------------------------------------------------------------- Karten

  const KIND = { rain: 'Regen', mixed: 'Schneeregen', snow: 'Schnee' };
  const rainValues = (h) => [
    ['Wahrscheinlichkeit', pct(h.pp || 0), C.rain],
    h.kind !== 'none' && [KIND[h.kind], f1(h.mm) + ' mm', h.kind === 'rain' ? C.blue : '#fff'],
    h.snow > 0 && ['Neuschnee', f1(h.snow) + ' cm', '#fff'],
    h.mm >= 0.1 && h.line != null && ['Grenze', f0(Math.round(h.line / 100) * 100) + ' m', C.dim],
  ];

  const CARDS = {
    jetzt: {
      name: 'Jetzt', icon: 'mdi:weather-partly-cloudy', size: 4,
      render(r, card) {
        const c = r.current, own = outdoor(card, r), stale = r.now - r.fetched > 3600;
        return '<div class="hero"><div class="heroicon">' + weather(c.cond, c.day) + '</div><div><div class="big">' + deg(own ? own.v : c.temp) + '</div><div class="what">' + c.title +
          '</div></div><div class="herotext"><span>' + icon('mdi:arrow-up') + deg(c.high) + '</span><span>' + icon('mdi:arrow-down') + deg(c.low) + '</span><span>gefühlt ' + deg(c.feels) + '</span>' +
          (own ? '<span>' + esc(own.name) + ' · Modell ' + deg(c.temp) + '</span>' : '') + (c.chill != null ? '<span>Windchill ' + deg(c.chill) + '</span>' : '') + '</div></div><div class="tiles six">' +
          tile('mdi:weather-windy', ms(c.wind) + ' ' + compass(c.dir), 'Böen ' + ms(c.gust)) + tile('mdi:thermometer-water', deg(c.dew), 'Taupunkt') +
          tile('mdi:water-percent', pct(c.hum), 'Feuchte') + tile('mdi:cloud', pct(c.cl), 'Wolken') +
          (c.hpa != null ? tile('mdi:gauge', f0(c.hpa) + ' hPa', 'Luftdruck') : '') + (c.vis != null ? tile('mdi:eye', dist(c.vis), 'Sicht') : '') + '</div>' +
          (stale ? note('Stand ' + time(r.fetched, r.tz) + ' – der Wetterdienst antwortet gerade nicht.') : '');
      },
    },

    regen: {
      name: 'Nächste 2 Stunden', icon: 'mdi:umbrella', size: 2,
      render(r) {
        const o = r.rain;
        if (!o) return null;
        const dry = o.state === 'dry', color = dry ? C.good : o.snow ? '#fff' : C.rain;
        const head = '<div class="row lead">' + badge(dry ? 'mdi:umbrella-closed-outline' : o.snow ? 'mdi:weather-snowy' : 'mdi:weather-rainy', color) +
          '<div><small>Nächste 2 Stunden</small><b>' + o.headline + '</b></div></div>';
        if (dry) return head;
        const scale = Math.max(2, Math.max.apply(null, o.slots.map((s) => s.mm)) * 4);
        return head + '<div class="slots">' + o.slots.map((s) => '<i style="height:' + Math.max(4, 48 * Math.min(1, (s.mm * 4) / scale)) + 'px;background:' +
          (s.mm < 0.1 ? 'rgba(255,255,255,.08)' : (s.snow == null ? o.snow : s.snow > 0) ? '#fff' : C.rain) + '"></i>').join('') + '</div><div class="slotlabels"><span>Jetzt</span><span>' +
          (o.slots[4] ? time(o.slots[4].t, r.tz) : '') + '</span><span>' + time(o.end, r.tz) + '</span></div>' +
          note('Wettermodell in 15-Minuten-Schritten, kein Radar. Schauer und Gewitter können abweichen.');
      },
    },

    stunden: {
      name: 'Stündlich', icon: 'mdi:clock-outline', size: 4, title: ['Die nächsten', 'Stunden'],
      render(r) {
        return '<div class="strip">' + r.hours.filter((h) => h.t + 3600 > r.now).map((h, i) =>
          (i && hour(h.t, r.tz) === '00' ? '<div class="sep"><span>' + wday(h.t, r.tz) + '</span></div>' : '') +
          '<div class="hour' + (i ? '' : ' on') + '"><small>' + (i ? hour(h.t, r.tz) : 'Jetzt') + '</small>' + weather(h.cond, h.day) + '<b>' + deg(h.temp) + '</b><small class="pp">' +
          ((h.pp || 0) >= 10 ? f0(h.pp) + '%' : '&nbsp;') + '</small><small class="wind">' + '<ha-icon icon="mdi:navigation" style="transform:rotate(' + (h.dir + 180) + 'deg)"></ha-icon>' + f0(h.wind) + '</small></div>').join('') + '</div>';
      },
    },

    temperatur: {
      name: 'Temperatur & Taupunkt', icon: 'mdi:thermometer', size: 5, title: ['Temperatur &', 'Taupunkt'],
      render(r, card, w) {
        const H = r.hours, all = [];
        H.forEach((h) => { all.push(h.temp, h.dew, h.feels); if (h.chill != null) all.push(h.chill); });
        const min = Math.floor(Math.min.apply(null, all) - 1), max = Math.max(Math.ceil(Math.max.apply(null, all) + 1), min + 4);
        const chart = timeChart({
          id: 't', w, h: 200, t0: H[0].t, t1: H[H.length - 1].t, tz: r.tz, nights: r.nights, min, max, marks: niceMarks(min, max, (v) => v + '°'),
          plot: (x, y) => {
            const P = (k) => H.map((h) => [x(h.t), y(h[k])]);
            let s = line(P('feels'), C.feels, 'stroke-dasharray="4 4" opacity=".85" style="stroke-width:1.5"') + line(P('dew'), C.dew);
            let seg = [];
            const flush = () => { if (seg.length > 1) s += line(seg, C.chill, 'stroke-dasharray="1 4" style="stroke-width:1.8"'); seg = []; };
            H.forEach((h) => { if (h.chill != null) seg.push([x(h.t), y(h.chill)]); else flush(); });
            flush();
            return s + line(P('temp'), C.orange, 'style="stroke-width:2.6;filter:drop-shadow(0 0 5px rgba(245,137,31,.55))"');
          },
        });
        return measure('t') + register(card, 't', chart, H, (h) => values(h.t, r.tz, [['Temperatur', deg(h.temp), C.orange], ['Gefühlt', deg(h.feels), C.feels],
          h.chill != null && ['Windchill', deg(h.chill), C.chill], ['Taupunkt', deg(h.dew), C.dew]])) +
          legend([['Temperatur', C.orange], ['Gefühlt', C.feels]].concat(H.some((h) => h.chill != null) ? [['Windchill', C.chill]] : [], [['Taupunkt', C.dew]]));
      },
    },

    niederschlag: {
      name: 'Niederschlag', icon: 'mdi:weather-rainy', size: 4, title: ['Regen &', 'Schnee'],
      render(r, card, w) {
        const H = r.hours, top = Math.max(2, Math.ceil(Math.max.apply(null, H.map((h) => h.mm)) * 1.15));
        const chart = timeChart({
          id: 'p', w, h: 160, right: 34, t0: H[0].t, t1: H[H.length - 1].t + 3600, tz: r.tz, nights: r.nights, min: 0, max: top,
          marks: [0, .5, 1].map((f) => ({ v: top * f, text: num(top * f), right: f * 100 + '%' })),
          plot: (x, y, per) => {
            const pts = H.map((h) => [x(h.t + 1800), y(((h.pp || 0) / 100) * top)]);
            let s = '<polygon fill="' + C.rain + '" opacity=".12" points="' + [[pts[0][0], y(0)]].concat(pts, [[pts[pts.length - 1][0], y(0)]]).map((p) => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ') + '"/>' +
              line(pts, C.rain, 'opacity=".8" style="stroke-width:1.5"');
            const bw = Math.max(1.5, per * .78);
            H.forEach((h) => {
              if (h.mm < 0.1) return;
              const bx = x(h.t + 1800) - bw / 2;
              s += rect(bx, y(h.sw), bw, y(0) - y(h.sw), '#fff', 1) + rect(bx, y(h.mm), bw, y(h.sw) - y(h.mm), C.blue, 1);
            });
            return s;
          },
        });
        return measure('p') + register(card, 'p', chart, H, (h) => values(h.t, r.tz, rainValues(h))) +
          legend([['Wahrscheinlichkeit', C.rain], ['Regen mm/h', C.blue], ['Schnee', '#fff']]) + snowLine(r.snow_line, r.elevation);
      },
    },

    wolken: {
      name: 'Wolken nach Höhe', icon: 'mdi:cloud', size: 4, title: ['Wolken nach', 'Höhe'],
      render(r, card, w) {
        const H = r.hours, rows = [['Hoch', 'c_high'], ['Mittel', 'c_mid'], ['Tief', 'c_low']];
        const tone = (v) => 'rgba(255,255,255,' + (Math.min(100, Math.max(0, v)) / 100 * .85 + .03).toFixed(2) + ')';
        const chart = timeChart({
          id: 'c', w, h: 150, left: 44, t0: H[0].t, t1: H[H.length - 1].t + 3600, tz: r.tz, nights: r.nights, min: 0, max: 3, now: r.now,
          plot: (x, y, per) => rows.map((row, i) => '<text x="0" y="' + (y(2.5 - i) + 4) + '">' + row[0] + '</text>' +
            H.map((h) => rect(x(h.t), y(3 - i) + 2, per + .4, y(2 - i) - y(3 - i) - 4, tone(h[row[1]]))).join('')).join(''),
        });
        return measure('c') + register(card, 'c', chart, H, (h) => values(h.t, r.tz, rows.map((row) => [row[0], pct(h[row[1]]), tone(h[row[1]])]))) +
          '<div class="fade"><span>wenig</span><i></i><span>viel</span></div>' + note('Hohe Wolken bei freiem Horizont bringen oft Farbe in den Sonnenauf- und -untergang.');
      },
    },

    foehn: {
      name: 'Föhn', icon: 'mdi:image-filter-hdr', size: 6, title: ['Föhn', ''],
      render(r, card, w) {
        const f = r.foehn;
        if (!f || !f.episodes.length) return null;
        const e = f.episodes[0], tint = e.strength === 2 ? C.orange : C.caution, strength = (d) => (Math.abs(d) >= 8 ? 2 : Math.abs(d) >= 4 ? 1 : 0);
        const color = (d) => ['rgba(255,255,255,.2)', C.caution, C.orange][strength(d)];
        const H = f.hours, limit = Math.max(10, Math.max.apply(null, H.map((h) => Math.abs(h.d))) + 1);
        const max = H.some((h) => h.d > 2) ? limit : 1.5, min = H.some((h) => h.d < -2) ? -limit : -1.5;
        const chart = timeChart({
          id: 'f', w, h: 140, left: 48, t0: H[0].t, t1: H[H.length - 1].t + 3600, tz: r.tz, min, max,
          marks: [-8, -4, 0, 4, 8].filter((v) => v >= min && v <= max).map((v) => ({ v, strong: v !== 0, text: ['kein', 'mäßig', 'kräftig'][strength(v)] })),
          plot: (x, y, per) => H.map((h) => rect(x(h.t) + per * .1, Math.min(y(0), y(h.d)), per * .8, Math.abs(y(h.d) - y(0)), color(h.d), 1)).join('') +
            (max > 1.5 ? '<text x="52" y="16">↑ Südföhn</text>' : '') + (min < -1.5 ? '<text x="52" y="118">↓ Nordföhn</text>' : ''),
        });
        const L = e.south, X = (v) => v * 3, n = f.place_north;
        const graphic = '<svg class="alps" viewBox="0 0 300 80" preserveAspectRatio="none"><defs><linearGradient id="m" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6b6b6f"/><stop offset="1" stop-color="#2a2a2d"/></linearGradient></defs>' +
          '<path d="M0 80L54 62 90 69 150 24 210 69 246 61 300 80Z" fill="url(#m)"/><g fill="#fff" opacity=".75"><circle cx="' + X(L ? 37 : 57) + '" cy="26" r="7"/><circle cx="' + X(L ? 40 : 60) + '" cy="22" r="9"/><circle cx="' + X(L ? 43 : 63) + '" cy="26" r="7"/></g>' +
          '<path d="M' + X(L ? 4 : 96) + ' 42Q' + X(L ? 30 : 70) + ' 5 150 7Q' + X(L ? 72 : 28) + ' 5 ' + X(L ? 90 : 10) + ' 58" fill="none" stroke="' + tint + '" stroke-width="' + (e.strength === 2 ? 4 : 3) + '" stroke-dasharray="8 6" stroke-linecap="round"/>' +
          '<path d="M0 -7L12 7-12 7Z" transform="translate(' + X(L ? 90 : 10) + ' 60) rotate(' + (L ? 150 : 210) + ')" fill="' + tint + '"/>' +
          '<circle cx="' + X(n ? 76 : 24) + '" cy="60" r="6" fill="#fff" stroke="#000" stroke-opacity=".5" stroke-width="2"/></svg><div class="ends"><span>Süden · ' + f.south + '</span><span>Alpenhauptkamm</span><span>' + f.north + ' · Norden</span></div>';
        return '<p class="lead">' + e.headline + '</p>' + f.episodes.slice(1, 3).map((x) => '<p class="sub">' + x.headline + '</p>').join('') + graphic + measure('f') +
          register(card, 'f', chart, H, (h) => values(h.t, r.tz, [[strength(h.d) ? (h.d >= 0 ? 'Südföhn ' : 'Nordföhn ') + ['', 'mäßig', 'kräftig'][strength(h.d)] : 'Kein Föhn', f1(h.d) + ' hPa', color(h.d)]])) +
          '<p>' + f.text + '</p>' + note('Druckunterschied ' + f.pair + ' laut Modell: ab 4 hPa Föhn in den Tälern, ab 8 hPa kräftig.');
      },
    },

    gruenland: {
      name: 'Grünland', icon: 'mdi:grass', size: 8, title: ['Grünland', '3 Tage'],
      render(r) {
        const D = r.grassland;
        if (!D.length) return null;
        const MOW = { hay: C.good, silage: C.good, fresh: C.caution, no: C.bad, dormant: C.dim };
        const row = (ic, name, cell) => '<tr><th>' + icon(ic) + '<span>' + name + '</span></th>' + D.map((d) => '<td>' + cell(d) + '</td>').join('') + '</tr>';
        const val = (v, a, b, color) => '<b' + (color ? ' style="color:' + color + '"' : '') + '>' + v + '</b>' + [a, b].filter(Boolean).map((s) => '<small>' + s + '</small>').join('');
        const verdict = (color, t, why) => '<b><i style="background:' + color + ';box-shadow:0 0 8px ' + color + '"></i>' + t + '</b><small>' + why + '</small>';
        const winter = D.some((d) => d.winter), snow = D.some((d) => d.snow > 0 || (d.snow_depth || 0) >= 1);
        return '<table><tr><th></th>' + D.map((d) => '<td><b class="dayname">' + d.title + '</b><small>' + deg(d.high) + ' / ' + deg(d.low) + '</small></td>').join('') + '</tr>' +
          row('mdi:content-cut', 'Mähen', (d) => verdict(MOW[d.mowing], d.mowing_text, d.mowing_reason)) +
          row('mdi:tractor', 'Gülle', (d) => verdict(RATING[d.slurry], d.slurry_text, d.slurry_reason)) +
          row('mdi:water', 'Regen', (d) => val(num(d.rain) + ' mm', d.probability != null && pct(d.probability))) +
          row('mdi:clock-outline', 'Mähfenster', (d) => val(d.window_text || '–', d.daylight_hours > 0 && d.dry_hours + ' h')) +
          row('mdi:calendar-check', 'Trocken am Stück', (d) => val(d.dry_days === 0 ? '–' : d.dry_days === 1 ? '1 Tag' : d.dry_days + ' Tage', null, null, d.dry_days >= 3 && C.good)) +
          (D.some((d) => d.et0 != null) ? row('mdi:weather-sunny', 'Abtrocknung', (d) => val(d.et0 == null ? '–' : num(d.et0) + ' mm', d.drying, d.sunshine != null && num(d.sunshine) + ' h Sonne')) : '') +
          row('mdi:sprout', 'Boden 6 cm', (d) => val(deg(d.soil), d.growth_text, null, d.growth === 'growing' && C.good)) +
          row('mdi:snowflake-thermometer', 'Tiefst', (d) => val(deg(d.low), d.frost ? 'Frost' : d.ground_frost && 'Bodenfrost', null, d.frost && C.rain)) +
          (winter ? row('mdi:image-filter-hdr', 'Schneefall&shy;grenze', (d) => val(d.snow_line ? d.snow_line.range : '–', !d.snow_line && 'trocken')) : '') +
          (winter && snow ? row('mdi:snowflake', 'Schnee', (d) => val(d.snow > 0 ? '+' + num(d.snow) + ' cm' : '–', (d.snow_depth || 0) >= 1 && f0(d.snow_depth) + ' cm liegen')) : '') + '</table>' +
          note('Heu braucht 3 trockene Tage (bei wenig Verdunstung 4), Silage 2. Mähfenster: taufrei und trocken bei Tageslicht. Gülle nach österreichischer Nitrat-Aktionsprogramm-Verordnung: Sperrfrist 30. Nov. bis 15. Feb., vom 1. Okt. bis 29. Nov. höchstens 60 kg N/ha, nie auf Schnee oder gefrorenen Boden.');
      },
    },

    tage: {
      name: '10 Tage', icon: 'mdi:calendar', size: 8, title: ['Die nächsten', '10 Tage'],
      render(r, card, w) {
        const low = Math.min.apply(null, r.days.map((d) => d.low)), high = Math.max.apply(null, r.days.map((d) => d.high)), full = Math.max(high - low, 1);
        return r.days.map((d) => {
          const open = card.open === d.t;
          const extra = d.snow >= 1 ? '<span style="color:#fff">' + f0(d.snow) + ' cm</span>' : (d.pp || 0) >= 20 ? f0(d.pp) + '%' : '';
          return '<div class="day' + (open ? ' open' : '') + '"><button data-open="' + d.t + '" aria-expanded="' + open + '"><span class="dn">' + d.label + '</span>' + weather(d.cond) + '<span class="dp">' + extra + '</span><span class="dl">' + deg(d.low) +
            '</span><span class="range"><i style="left:' + ((d.low - low) / full * 100) + '%;width:' + Math.max(4, (d.high - d.low) / full * 100) + '%"></i></span><span class="dh">' + deg(d.high) + '</span>' + icon('mdi:chevron-down', null, 'chev') + '</button>' +
            (open ? dayDetail(r, card, d, w) : '') + '</div>';
        }).join('');
      },
    },

    chancen: {
      name: 'Fotochancen', icon: 'mdi:camera-iris', size: 5, title: ['Foto', 'Chancen'],
      render(r) {
        const tint = { sunrise: C.orange, sunset: C.orange, fog: C.rain, sea: '#D9D9D9', snow: '#fff', astro: C.violet, aurora: C.good };
        return r.chances.map((i) => '<div class="row item">' + badge(i.icon, tint[i.key]) + '<div><b>' + i.title + ' <small class="inline">' + i.when + '</small></b><small>' + i.detail + '</small></div><span class="pill" style="color:' +
          chance(i.value) + ';background:' + chance(i.value) + '26">' + i.badge + '</span></div>').join('') + note('Prozent = Chance laut Modell, keine Garantie.');
      },
    },

    nebel: {
      name: 'Nebel & Wolkenmeer', icon: 'mdi:weather-fog', size: 7, title: ['Nebel &', 'Wolkenmeer'],
      render(r, card, w) {
        const m = r.mist, H = r.hours;
        const chart = timeChart({
          id: 'n', w, h: 100, left: 38, t0: H[0].t, t1: H[H.length - 1].t + 3600, tz: r.tz, nights: r.nights, min: 0, max: 100,
          marks: [0, 50, 100].map((v) => ({ v, text: v + '%' })),
          plot: (x, y, per) => H.map((h) => rect(x(h.t) + per * .1, y(h.fog), per * .8, y(0) - y(h.fog), 'rgba(111,214,255,' + (h.fog / 120 + .15).toFixed(2) + ')', 1)).join(''),
        });
        return '<p class="lead">' + m.title + ': ' + m.headline + '</p>' + bar('Nebel im Tal', m.fog, m.fog >= 25 ? time(m.fog_time, r.tz) : '') + bar('Wolkenmeer', m.sea, m.top != null ? '≤ ' + f0(m.top) + ' m' : '') +
          layers(r, w) + section('Nebel nächste 3 Tage') + measure('n') + register(card, 'n', chart, H, (h) => values(h.t, r.tz, [['Nebel', h.fog + ' %', C.rain]])) +
          '<button class="more" data-toggle="why">' + (card.flags.why ? 'Weniger anzeigen' : 'Warum diese Einschätzung?') + '</button>' + (card.flags.why ? why(r, w) : '');
      },
    },

    licht: {
      name: 'Licht', icon: 'mdi:weather-sunset', size: 5, title: ['Goldenes', 'Licht'],
      render(r, card) {
        const i = card.flags.morgen ? 1 : 0, l = r.light[i], tz = r.tz;
        const slot = (name, color, s) => '<div class="slot"><i style="background:' + color + '"></i><div><small>' + name + '</small><b>' + span(s, tz) + '</b></div></div>';
        const col = (title, ic, t, slots, sky) => '<div class="col"><small>' + title + '</small><div class="sun">' + icon(ic, C.orange) + time(t, tz) + '</div>' + slots +
          (sky ? '<span class="pill small" style="color:' + chance(sky.value) + ';background:' + chance(sky.value) + '26">' + sky.label + '</span>' : '') + '</div>';
        return '<div class="seg"><button class="' + (i ? '' : 'on') + '" data-set="morgen:0">Heute</button><button class="' + (i ? 'on' : '') + '" data-set="morgen:1">Morgen</button></div><div class="cols">' +
          col('Früh', 'mdi:weather-sunset-up', l.sunrise, slot('Blaue Stunde', '#6A6CFF', l.morning_blue) + slot('Goldene Stunde', C.orange, l.morning_golden), l.sky_sunrise) +
          col('Abend', 'mdi:weather-sunset-down', l.sunset, slot('Goldene Stunde', C.orange, l.evening_golden) + slot('Blaue Stunde', '#6A6CFF', l.evening_blue), l.sky_sunset) + '</div>' +
          note('Zeiten für flachen Horizont – hinter Bergen geht die Sonne früher unter.');
      },
    },

    luft: {
      name: 'Luft & Fernsicht', icon: 'mdi:binoculars', size: 4, title: ['Luft &', 'Fernsicht'],
      render(r) {
        const a = r.air;
        if (!a) return null;
        const color = (x) => (x.blocked ? C.dim : ['#C7CBD1', C.good, '#C7CBD1', C.caution, C.orange][x.level]), n = a.now;
        return (n ? '<div class="row lead">' + badge(n.icon, color(n)) + '<div><b>' + n.title + '</b><small>' + [n.dust != null && 'Staub ' + f0(n.dust) + ' µg/m³', n.aod != null && 'Trübung (AOD) ' + n.aod.toFixed(2).replace('.', ',')].filter(Boolean).join(' · ') +
          '</small></div></div><p>' + n.tip + '</p>' : '') + '<div class="tiles even">' + a.days.map((d) => '<div class="tile"><small>' + d.label + '</small>' + icon(d.icon, color(d)) + '<small class="strong">' + d.text + '</small></div>').join('') + '</div>' +
          note('Staub und Trübung vom Copernicus-Atmosphärendienst (CAMS). Saharastaub ab 25 µg/m³. Regen, tiefe Wolken und schlechte Sicht gehen vor.');
      },
    },

    astro: {
      name: 'Mond & Astro', icon: 'mdi:moon-waning-crescent', size: 8, title: ['Mond &', 'Sterne'],
      render(r) {
        const m = r.moon, tz = r.tz, au = r.aurora;
        const event = (e, first) => '<div class="event' + (first ? ' first' : '') + '"><div class="row">' + icon(e.icon, e.blood ? C.bad : e.special ? C.orange : '#fff') + '<div><small>' + (first ? 'Nächstes Ereignis' : 'Demnächst') + '</small><b>' + e.title + '</b>' +
          (e.subtitle ? '<small>' + e.subtitle + '</small>' : '') + '</div><div class="end"><small>' + e.date + '</small><b>' + e.time + '</b><small>' + e.countdown + '</small></div></div>' +
          (e.eclipse ? '<small>' + e.eclipse.text + '</small><small style="color:' + (e.eclipse.visible ? C.good : 'inherit') + '">' + (e.eclipse.visible ? 'Hier sichtbar' : 'Hier nicht sichtbar – Mond unter dem Horizont') + '</small>' : '') + '</div>';
        return '<div class="row moon">' + moonDisc(m) + '<div><b class="h">' + m.phase + '</b><small>' + m.illumination + ' % beleuchtet · ' + f1(m.age) + ' Tage alt</small><small>Abstand ' + f0(m.distance) + ' km</small></div><div class="end"><small>' +
          icon('mdi:arrow-up') + time(m.rise, tz) + '</small><small>' + icon('mdi:arrow-down') + time(m.set, tz) + '</small></div></div>' + event(m.next, true) + m.specials.map((e) => event(e)).join('') +
          '<div class="tiles even">' + m.phases.map((p) => '<div class="tile">' + icon(p.icon, '#fff') + '<small>' + p.name + '</small><small class="strong">' + p.date + '</small><small>' + p.time + '</small></div>').join('') + '</div>' +
          section('Sternenhimmel') + (r.astro.windows.length ? r.astro.windows.map((x) => '<div class="row">' + icon('mdi:creation', C.good) + '<div><b>' + x.text + '</b></div>' + (x.milky_way ? '<span class="pill small" style="color:' + C.orange + ';background:' + C.orange + '26">Milchstraße</span>' : '') + '</div>').join('')
            : '<p class="sub">Kein Astro-Fenster in der nächsten Nacht – zu viele Wolken, zu heller Mond oder keine astronomische Nacht.</p>') +
          (au ? section('Nordlicht <span>Kp nötig ≈ ' + f0(au.required) + '</span>') + (au.text ? '<p class="sub">' + au.text + '</p>' : au.windows.map((x) => '<div class="row">' + icon('mdi:aurora', C.good) + '<div><b>' + x.text + '</b></div><span class="pill small" style="color:' + C.good + ';background:' + C.good + '26">' +
            (x.strong ? 'auch mit bloßem Auge' : 'auf Fotos') + '</span></div>').join('')) : '') +
          note('Astro: Sonne unter −18°, unter 25 % Wolken, Mond unter dem Horizont oder unter 30 % beleuchtet. Nordlicht: Kp-Prognose der NOAA.');
      },
    },

    tau: {
      name: 'Tau & Beschlag', icon: 'mdi:water', size: 4, title: ['Tau &', 'Beschlag'],
      render(r) {
        const d = r.dew, c = RATING[d.lens];
        return '<p class="lead"><i class="dot" style="background:' + c + ';box-shadow:0 0 8px ' + c + '"></i>Objektiv: ' + d.lens_text + '</p><div class="tiles">' + tile('mdi:thermometer', f1(d.temp) + '°', 'Temperatur') + tile('mdi:thermometer-water', f1(d.dew) + '°', 'Taupunkt') + tile('mdi:arrow-expand-vertical', f1(d.spread) + '°', 'Spread') +
          '</div><div class="row">' + icon(d.surface === 'hoarfrost' ? 'mdi:snowflake' : 'mdi:leaf', C.rain) + '<div><b>' + d.title + ': ' + d.surface_text + '</b></div></div>' + note('Spread = Temperatur minus Taupunkt. Unter 2 °C beschlägt die Linse leicht.');
      },
    },

    schnee: {
      name: 'Frisch verschneit', icon: 'mdi:snowflake', size: 4, title: ['Frisch', 'verschneit'],
      render(r) {
        const s = r.snow;
        if (!s) return null;
        return bar(s.reason, s.value, s.when) + '<div class="tiles">' + tile('mdi:snowflake', f0(s.amount) + ' cm', 'Neuschnee') + ((s.depth || 0) >= 1 ? tile('mdi:ruler', f0(s.depth) + ' cm', 'Schneehöhe') : '') +
          (s.line ? tile('mdi:image-filter-hdr', s.line.range, 'Schneefallgrenze') : '') + '</div>' + note('Am schönsten, wenn es nach dem Schneefall aufklart und kalt bleibt. Über 2 °C fällt er schnell von den Ästen.');
      },
    },
  };

  function badge(ic, color) { return '<div class="badge" style="color:' + color + ';background:' + color + (color.length === 7 ? '22' : '2') + '">' + icon(ic) + '</div>'; }

  function dayDetail(r, card, d, w) {
    const H = r.hours.filter((h) => date(h.t, r.tz) === date(d.t, r.tz));
    let s = '<div class="detail"><b>' + d.title + '</b><div class="tiles">' + tile('mdi:water', f1(d.mm) + ' mm', d.pp != null ? pct(d.pp) : '–') + (d.snow >= 0.1 ? tile('mdi:snowflake', f1(d.snow) + ' cm', 'Neuschnee') : '') + tile('mdi:weather-windy', ms(d.gust), 'Böen max.') +
      tile('mdi:weather-sunset-up', time(d.sunrise, r.tz), 'Aufgang') + tile('mdi:weather-sunset-down', time(d.sunset, r.tz), 'Untergang') + '</div>' + snowLine(d.line, r.elevation);
    if (H.length < 2) return s + (H.length ? '' : note('Stündliche Werte gibt es für die nächsten 3 Tage.')) + '</div>';
    const all = H.reduce((a, h) => a.concat(h.temp, h.feels), []), low = Math.floor(Math.min.apply(null, all) - 2), high = Math.ceil(Math.max.apply(null, all) + 4), band = (high - low) * .4;
    const mm = (v) => low - band + Math.min(4, v) / 4 * band * .85;
    const chart = timeChart({
      id: 'd', w, h: 190, t0: d.t - 1800, t1: d.t + 23.5 * 3600, tz: r.tz, min: low - band, max: high, marks: niceMarks(low, high, (v) => v + '°'),
      plot: (x, y, per) => H.map((h) => { const bx = x(h.t) - per * .4, bw = per * .8, z = y(mm(0)); return rect(bx, y(mm((h.pp || 0) / 25)), bw, z - y(mm((h.pp || 0) / 25)), 'rgba(111,214,255,.18)', 1) + rect(bx, y(mm(h.sw)), bw, z - y(mm(h.sw)), '#fff', 1) + rect(bx, y(mm(h.mm)), bw, y(mm(h.sw)) - y(mm(h.mm)), C.blue, 1); }).join('') +
        line(H.map((h) => [x(h.t), y(h.feels)]), C.feels, 'stroke-dasharray="4 4" opacity=".8" style="stroke-width:1.5"') + line(H.map((h) => [x(h.t), y(h.temp)]), C.orange, 'style="stroke-width:3;filter:drop-shadow(0 0 5px rgba(245,137,31,.55))"') +
        H.filter((h) => +hour(h.t, r.tz) % 3 === 0).map((h) => '<text class="val" x="' + x(h.t) + '" y="' + (y(h.temp) - 9) + '" text-anchor="middle">' + deg(h.temp) + '</text>').join(''),
    });
    s += measure('d') + register(card, 'd', chart, H, (h) => values(h.t, r.tz, [['Temperatur', deg(h.temp), C.orange], ['Gefühlt', deg(h.feels), C.feels]].concat(rainValues(h), [['Wind', ms(h.wind) + ' ' + compass(h.dir), C.dim]])));
    return s + '<div class="strip">' + H.map((h) => '<div class="hour"><small>' + hour(h.t, r.tz) + '</small>' + weather(h.cond, h.day) + '<b>' + deg(h.temp) + '</b><small style="color:' + C.feels + '">' + deg(h.chill != null ? h.chill : h.feels) + '</small><small class="pp">' + ((h.pp || 0) >= 10 ? f0(h.pp) + '%' : '&nbsp;') + '</small></div>').join('') + '</div></div>';
  }

  // Schema: Tal, Nebelschicht bis zur Obergrenze, Gipfel darüber
  function layers(r, w) {
    const m = r.mist, g = r.elevation, top = m.diagram_top, h = 120, ceil = Math.max(2500, (top == null ? g : top) + 800), floor = Math.max(0, g - 150);
    const y = (v) => h - (v - floor) / (ceil - floor) * h;
    const fogY = top != null ? y(top) : m.fog >= 25 ? y(g + 120) : h;
    const pts = [[0, .55], [.12, .3], [.22, .5], [.36, .12], [.5, .62], [.62, .9], [.72, .62], [.84, .22], [.93, .4], [1, .32]];
    return '<svg class="layers" width="' + w + '" height="' + h + '"><defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2E3D57"/><stop offset="1" stop-color="#18191C"/></linearGradient><linearGradient id="fog" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".75"/><stop offset="1" stop-color="#fff" stop-opacity=".4"/></linearGradient></defs>' +
      '<rect width="' + w + '" height="' + h + '" fill="url(#sky)"/><path fill="#0E0F11" d="M0 ' + h + pts.map((p) => 'L' + p[0] * w + ' ' + p[1] * h).join('') + 'L' + w + ' ' + h + 'Z"/>' + rect(0, fogY, w, h - fogY, 'url(#fog)') +
      (top != null ? '<line x1="0" x2="' + w + '" y1="' + y(top) + '" y2="' + y(top) + '" stroke="#fff" stroke-dasharray="4 3"/><text class="tag" x="' + (w - 10) + '" y="' + Math.max(16, y(top) - 7) + '" text-anchor="end">Obergrenze ≈ ' + f0(m.top) + ' m</text>' : '') +
      '<text class="tag" x="10" y="' + (h - 10) + '">Hier: ' + f0(g) + ' m</text></svg>';
  }

  function why(r, w) {
    const m = r.mist, p = m.profile, P = p.points, h = 190, l = 46, b = 22, ground = Math.max(0, r.elevation - 100);
    const ts = P.map((x) => x[1]), min = Math.floor(Math.min.apply(null, ts) - 1), max = Math.ceil(Math.max.apply(null, ts) + 1);
    const x = (t) => l + (t - min) / (max - min) * (w - l - 10), y = (v) => 6 + (1 - (v - ground) / (3500 - ground)) * (h - b - 6);
    let s = '<svg class="chart" width="' + w + '" height="' + h + '">';
    [500, 1000, 1500, 2000, 2500, 3000].filter((v) => v > ground).forEach((v) => { s += '<line x1="' + l + '" x2="' + w + '" y1="' + y(v) + '" y2="' + y(v) + '" stroke="rgba(255,255,255,.07)"/><text x="' + (l - 6) + '" y="' + (y(v) + 3) + '" text-anchor="end">' + f0(v) + ' m</text>'; });
    niceMarks(min, max, (v) => v + '°').forEach((k) => { s += '<text x="' + x(k.v) + '" y="' + (h - 5) + '" text-anchor="middle">' + k.text + '</text>'; });
    if (p.top != null) s += rect(l, y(p.top), w - l, y(r.elevation) - y(p.top), 'rgba(255,255,255,.07)') + '<line x1="' + l + '" x2="' + w + '" y1="' + y(p.top) + '" y2="' + y(p.top) + '" stroke="#fff" opacity=".5" stroke-dasharray="4 3"/>';
    s += line(P.map((q) => [x(q[1]), y(q[0])]), C.orange) + P.map((q) => '<circle cx="' + x(q[1]) + '" cy="' + y(q[0]) + '" r="3" fill="' + C.orange + '"/>').join('') + '</svg>';
    return (m.reasons.length ? section('Nebel um ' + time(m.fog_time, r.tz)) + m.reasons.map((q) => '<div class="reason"><span>' + q.text + '</span><b style="color:' + (q.points > 0 ? C.rain : C.dim) + '">' + (q.points > 0 ? '+' : '') + q.points + '</b></div>').join('') : '') +
      section('Temperatur nach Höhe <span>' + p.label + '</span>') + s + '<p class="sub">' + p.text + '</p>' + note('Modelle glätten Täler: echte Inversionen sind oft kräftiger.');
  }

  // Mondscheibe mit der echten Beleuchtung
  function moonDisc(m) {
    const R = 24, lit = m.illumination / 100, waxing = m.value < .5, rx = Math.abs(1 - 2 * lit) * R, side = waxing ? 1 : 0, inner = (lit > .5) === waxing ? 1 : 0;
    return '<svg class="disc" width="56" height="56" viewBox="-28 -28 56 56"><circle r="' + R + '" fill="#2B2C30"/>' + (lit > .005 ? '<path fill="#F4EEDF" d="M0 ' + -R + 'A' + R + ' ' + R + ' 0 0 ' + side + ' 0 ' + R + 'A' + rx + ' ' + R + ' 0 0 ' + inner + ' 0 ' + -R + 'Z"/>' : '') + '</svg>';
  }

  // ---------------------------------------------------------------- Aussehen

  const CSS = `
  :host { display: block; --fm-pad: 16px; --fm-r: var(--ha-card-border-radius, 22px); --fm-in: max(8px, calc(var(--fm-r) - var(--fm-pad) + 4px)); }
  ha-card { display: block; box-sizing: border-box; height: 100%; padding: var(--fm-pad); overflow: hidden; color: var(--primary-text-color, #fff);
    font-family: 'Instrument Sans', var(--ha-font-family-body, system-ui), sans-serif; font-size: 14px; line-height: 1.4;
    background: var(--ha-card-background, linear-gradient(170deg, #2B2C30, #18191C 55%, #0D0D0F));
    border: 1px solid var(--ha-card-border-color, rgba(255,255,255,.10)); border-radius: var(--fm-r);
    box-shadow: var(--ha-card-box-shadow, 0 0 36px -4px rgba(255,236,214,.20), 0 14px 34px -14px rgba(0,0,0,.70)); font-variant-numeric: tabular-nums; }
  .body { display: flex; flex-direction: column; gap: 12px; }
  h3 { margin: 0 0 12px; font-size: 19px; font-weight: 600; letter-spacing: -.02em; line-height: 1.15; display: flex; align-items: center; gap: 9px; }
  h3 em { font-style: italic; font-weight: 300; color: var(--primary-color, #59B233); }
  h3 ha-icon { --mdc-icon-size: 20px; color: var(--primary-color, #59B233); filter: drop-shadow(0 0 6px rgba(89,178,51,.6)); }
  h4 { margin: 4px 0 -4px; font-size: 12px; font-weight: 600; color: var(--secondary-text-color, rgba(255,255,255,.65)); display: flex; justify-content: space-between; }
  p { margin: 0; } b { font-weight: 600; } small { font-size: 12px; color: var(--secondary-text-color, rgba(255,255,255,.65)); }
  .lead { font-size: 15px; font-weight: 500; } .sub { color: var(--secondary-text-color, rgba(255,255,255,.65)); }
  .note { font-size: 11.5px; line-height: 1.4; color: rgba(255,255,255,.45); }
  button { font: inherit; color: inherit; background: none; border: 0; padding: 0; cursor: pointer; -webkit-tap-highlight-color: transparent; }
  ha-icon { --mdc-icon-size: 20px; flex: none; display: inline-flex; }
  .dot { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 8px; }

  .hero { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
  .heroicon ha-icon { --mdc-icon-size: 72px; filter: drop-shadow(0 0 16px rgba(255,236,214,.35)); }
  .big { font-size: 64px; font-weight: 700; line-height: .95; letter-spacing: -.04em; }
  .what { font-size: 16px; font-weight: 600; margin-top: 4px; }
  .herotext { margin-left: auto; display: grid; gap: 2px; text-align: right; color: var(--secondary-text-color, rgba(255,255,255,.65)); }
  .herotext ha-icon { --mdc-icon-size: 14px; margin-right: 3px; vertical-align: -2px; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(84px, 1fr)); gap: 8px; } .tiles.six { grid-template-columns: repeat(3, 1fr); } :host([wide]) .tiles.six { grid-template-columns: repeat(6, 1fr); } .tiles.even { grid-template-columns: repeat(auto-fit, minmax(68px, 1fr)); }
  .tile { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; padding: 10px 4px; border-radius: var(--fm-in); background: rgba(255,255,255,.05); text-align: center; min-width: 0; }
  .tile ha-icon { --mdc-icon-size: 18px; opacity: .9; margin-bottom: 2px; } .tile b { white-space: nowrap; } .tile small { font-size: 11px; line-height: 1.25; } .tile .strong { color: inherit; font-weight: 600; }
  .row { display: flex; align-items: center; gap: 12px; } .row > div { min-width: 0; flex: 1; } .row > div > b, .row > div > small { display: block; } .row .badge, .row > .end { flex: none; } .row .inline { display: inline; font-weight: 400; margin-left: 4px; }
  .row.item + .row.item { border-top: 1px solid rgba(255,255,255,.07); padding-top: 10px; } .body > .row.item { margin: -1px 0; }
  .end { text-align: right; } .end ha-icon { --mdc-icon-size: 13px; margin-right: 3px; vertical-align: -2px; }
  .badge { width: 38px; height: 38px; border-radius: 50%; display: grid; place-items: center; }
  .pill { flex: none; min-width: 52px; box-sizing: border-box; padding: 4px 10px; border-radius: 999px; font-weight: 700; text-align: center; white-space: nowrap; } .pill.small { font-size: 11.5px; min-width: 0; padding: 3px 9px; align-self: flex-start; }
  .row .pill.small { align-self: center; }

  .slots { display: flex; align-items: flex-end; gap: 5px; height: 48px; } .slots i { flex: 1; border-radius: 4px; } .slotlabels { display: flex; justify-content: space-between; margin-top: -6px; font-size: 11px; color: rgba(255,255,255,.55); }
  .strip { display: flex; gap: 4px; overflow-x: auto; margin: 0 calc(-1 * var(--fm-pad)); padding: 0 var(--fm-pad) 2px; scrollbar-width: none; -webkit-overflow-scrolling: touch; } .strip::-webkit-scrollbar { display: none; }
  .hour { flex: none; width: 48px; display: flex; flex-direction: column; align-items: center; gap: 5px; padding: 8px 0; border-radius: var(--fm-in); } .hour.on { background: rgba(255,255,255,.08); } .hour b { font-size: 15px; } .hour ha-icon { --mdc-icon-size: 24px; }
  .pp, .dp { color: #6FD6FF; } .wind { display: flex; align-items: center; gap: 2px; } .wind ha-icon { --mdc-icon-size: 10px; }
  .sep { flex: none; width: 20px; display: grid; place-items: center; color: var(--primary-color, #59B233); font-size: 11px; font-weight: 700; } .sep span { transform: rotate(-90deg); }

  .chart { display: block; touch-action: pan-y; cursor: crosshair; user-select: none; -webkit-user-select: none; } .chart text, .layers text { fill: rgba(255,255,255,.5); font: 500 10.5px 'Instrument Sans', system-ui, sans-serif; } .chart text.day { fill: var(--primary-color, #59B233); font-weight: 700; } .chart text.val { fill: #fff; font-weight: 600; }
  .layers { display: block; border-radius: var(--fm-in); } .layers text.tag { fill: #fff; font-weight: 600; paint-order: stroke; stroke: rgba(0,0,0,.55); stroke-width: 3px; }
  .measure { min-height: 20px; display: flex; flex-wrap: wrap; gap: 2px 12px; font-size: 12px; color: rgba(255,255,255,.45); margin-bottom: -6px; } .measure.on { color: inherit; } .measure span { white-space: nowrap; } .measure i, .legend i { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 5px; }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 11.5px; color: rgba(255,255,255,.65); margin-top: -4px; }
  .fade { display: flex; align-items: center; gap: 8px; font-size: 11.5px; color: rgba(255,255,255,.65); } .fade i { flex: 1; height: 6px; border-radius: 9px; background: linear-gradient(90deg, rgba(255,255,255,.04), rgba(255,255,255,.88)); }
  .alps { display: block; width: 100%; height: 80px; } .ends { display: flex; justify-content: space-between; font-size: 11px; color: rgba(255,255,255,.55); margin-top: -8px; }

  .bar > div { display: flex; align-items: baseline; gap: 10px; } .bar span { flex: 1; font-weight: 500; } .bar > i { display: block; height: 6px; margin-top: 6px; border-radius: 9px; background: rgba(255,255,255,.08); } .bar em { display: block; height: 100%; border-radius: 9px; }
  table { width: 100%; border-collapse: collapse; table-layout: fixed; } th { width: 23%; text-align: left; font-weight: 400; } th ha-icon { --mdc-icon-size: 16px; opacity: .6; margin-right: 6px; vertical-align: middle; } th span { font-size: 12px; color: rgba(255,255,255,.65); }
  td, th { padding: 7px 8px 7px 0; vertical-align: top; overflow-wrap: anywhere; } tr + tr td, tr + tr th { border-top: 1px solid rgba(255,255,255,.07); } td b, td small { display: block; } td b { font-size: 13px; } td small { font-size: 11px; line-height: 1.3; } td b i { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; } td b.dayname { font-size: 15px; }

  .day + .day { border-top: 1px solid rgba(255,255,255,.07); } .card-tage .body { gap: 0; } .day > button { width: 100%; display: grid; grid-template-columns: 50px 28px 42px 34px 1fr 34px 18px; align-items: center; gap: 8px; padding: 10px 0; text-align: left; font-size: 15px; } .dp { font-size: 12px; } .dl { text-align: right; color: rgba(255,255,255,.6); } .chev { --mdc-icon-size: 18px; opacity: .4; transition: transform .2s; } .open .chev { transform: rotate(180deg); } .dn { font-weight: 600; }
  .range { position: relative; height: 6px; border-radius: 9px; background: rgba(255,255,255,.08); } .range i { position: absolute; top: 0; bottom: 0; border-radius: 9px; background: linear-gradient(90deg, #6FD6FF, #F5891F); }
  .detail { display: flex; flex-direction: column; gap: 12px; padding: 4px 0 14px; }
  .seg { display: flex; padding: 4px; border-radius: 999px; background: rgba(255,255,255,.07); } .seg button { flex: 1; padding: 8px; border-radius: 999px; font-weight: 600; } .seg .on { background: #fff; color: #0B0B0C; }
  .cols { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; } .col { display: flex; flex-direction: column; gap: 9px; padding: 12px; border-radius: var(--fm-in); background: rgba(255,255,255,.05); min-width: 0; } .sun { display: flex; align-items: center; gap: 7px; font-size: 22px; font-weight: 600; letter-spacing: -.02em; } .slot { display: flex; gap: 8px; } .slot > i { width: 4px; border-radius: 4px; } .slot small, .slot b { display: block; }
  .moon .h { font-size: 17px; } .disc { flex: none; filter: drop-shadow(0 0 10px rgba(255,236,214,.35)); } .event { padding: 10px 12px; border-radius: var(--fm-in); background: rgba(255,255,255,.04); } .event.first { background: rgba(255,255,255,.08); } .event > small { display: block; margin-top: 4px; }
  .more { align-self: flex-start; color: var(--primary-color, #59B233); font-weight: 600; padding: 4px 0; } .reason { display: flex; justify-content: space-between; font-size: 13px; margin: -5px 0; }
  .empty { color: rgba(255,255,255,.5); }
  `;

  // ---------------------------------------------------------------- Datenverbindung (eine für alle Karten)

  const feeds = new Map();
  function feed(hass, entry) {
    const key = entry || '';
    let f = feeds.get(key);
    if (f && f.connection === hass.connection) return f;
    f = { connection: hass.connection, cards: new Set(), report: null, error: null, unsub: null, busy: false };
    f.push = () => f.cards.forEach((c) => c.update());
    f.start = () => {
      if (f.busy || f.unsub || !f.cards.size) return;
      f.busy = true;
      const msg = { type: 'fmfoto_weather/subscribe' };
      if (entry) msg.entry_id = entry;
      f.connection.subscribeMessage((r) => { f.report = r; f.error = null; f.push(); }, msg).then(
        (unsub) => { f.busy = false; f.unsub = unsub; if (!f.cards.size) f.stop(); },
        (e) => { f.busy = false; f.error = (e && e.message) || 'Keine Verbindung'; f.push(); setTimeout(f.start, 15000); });
    };
    f.stop = () => { if (f.unsub) { const u = f.unsub; f.unsub = null; Promise.resolve(u()).catch(() => {}); } };
    feeds.set(key, f);
    return f;
  }

  // ---------------------------------------------------------------- Element

  class FmfotoCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: 'open' });
      // Sofort als Block anzeigen, sonst hat die Karte keine Breite und zeichnet nie
      this.shadowRoot.innerHTML = '<style>' + CSS + '</style>';
      // HA lässt ausgeblendete Karten sonst nicht in der Seite, dann kämen Föhn und Schnee nie wieder
      this.connectedWhileHidden = true;
      this.charts = {}; this.flags = {}; this.open = null; this.w = 0;
      this.shadowRoot.addEventListener('click', (e) => this.click(e));
      const move = (e) => this.measure(e);
      this.shadowRoot.addEventListener('pointerdown', move);
      this.shadowRoot.addEventListener('pointermove', move);
      ['pointerup', 'pointercancel', 'pointerleave'].forEach((n) => this.addEventListener(n, (e) => { if (e.pointerType !== 'mouse' || n === 'pointerleave') this.release(); }));
    }

    setConfig(config) { this.config = config || {}; this.last = null; if (this._hass) { this.hass = this._hass; this.update(); } }

    set hass(hass) {
      this._hass = hass;
      const f = feed(hass, this.config && this.config.entry_id);
      if (f !== this.feed) { this.detach(); this.feed = f; if (this.isConnected) this.attach(); }
      // Neu zeichnen, sobald der Außenfühler einen neuen Wert hat
      const id = sensorId(this, f.report), st = id && hass.states ? hass.states[id] : null;
      if (st !== this.sensorState) { this.sensorState = st; if (this.isConnected) this.update(); }
    }

    get hass() { return this._hass; }

    connectedCallback() {
      if (!this.observer) {
        this.observer = new ResizeObserver(() => {
          const w = this.inner();
          if (w && Math.abs(w - this.w) > 2) this.update(true);
        });
      }
      this.observer.observe(this);
      this.attach();
    }

    disconnectedCallback() { this.observer.disconnect(); this.detach(); }

    attach() { if (this.feed) { this.feed.cards.add(this); this.feed.start(); this.update(); } }

    detach() { if (this.feed) { const f = this.feed; f.cards.delete(this); setTimeout(() => { if (!f.cards.size) f.stop(); }, 5000); } }

    inner() { return Math.floor(this.clientWidth - 34); }

    update() {
      const f = this.feed, def = this.def;
      if (!f) return;
      const w = this.inner();
      let html = null, hide = false;
      if (f.report) {
        if (w < 50 && this.style.display !== 'none') return;
        this.charts = {};
        this.w = w;
        this.toggleAttribute('wide', w >= 560);
        html = def.render(f.report, this, Math.max(200, w));
        hide = html == null;
      } else html = '<p class="empty">' + (f.error ? esc(f.error) : 'Wetter wird geladen …') + '</p>';
      // Karten ohne Aussage (z. B. Föhn, wenn keiner kommt) verschwinden wie in der App
      const display = hide ? 'none' : '';
      if (this.style.display !== display) {
        this.style.display = display;
        this.hidden = hide;
        this.dispatchEvent(new CustomEvent('card-visibility-changed', { detail: { value: !hide }, bubbles: true, composed: true }));
      }
      if (hide || html === this.last) return;
      this.last = html;
      const strip = this.shadowRoot.querySelector('.strip'), scroll = strip ? strip.scrollLeft : 0;
      this.shadowRoot.innerHTML = '<style>' + CSS + '</style><ha-card class="card-' + this.key + '">' + (def.title ? '<h3>' + icon(def.icon) + '<span>' + def.title[0] + (def.title[1] ? ' <em>' + def.title[1] + '</em>' : '') + '</span></h3>' : '') + '<div class="body">' + html + '</div></ha-card>';
      if (scroll) this.shadowRoot.querySelector('.strip').scrollLeft = scroll;
    }

    click(e) {
      const el = e.target.closest('[data-open],[data-toggle],[data-set]');
      if (!el) return;
      const d = el.dataset;
      if (d.open) this.open = this.open === +d.open ? null : +d.open;
      else if (d.toggle) this.flags[d.toggle] = !this.flags[d.toggle];
      else { const p = d.set.split(':'); this.flags[p[0]] = p[1] === '1'; }
      this.update();
    }

    measure(e) {
      const svg = e.target.closest && e.target.closest('svg[data-chart]');
      if (!svg) { if (e.pointerType === 'mouse') this.release(); return; }
      const c = this.charts[svg.dataset.chart];
      if (!c) return;
      const s = c.scale, t = s.t0 + ((e.clientX - svg.getBoundingClientRect().left - s.left) / s.width) * (s.t1 - s.t0);
      let hit = c.list[0];
      c.list.forEach((h) => { if (h.t <= t + (svg.dataset.chart === 't' || svg.dataset.chart === 'd' ? 1800 : 0)) hit = h; });
      const x = s.left + ((hit.t + (svg.dataset.chart === 't' || svg.dataset.chart === 'd' ? 0 : 1800) - s.t0) / (s.t1 - s.t0)) * s.width;
      const cursor = svg.querySelector('.cursor');
      cursor.setAttribute('x1', x); cursor.setAttribute('x2', x);
      const out = this.shadowRoot.querySelector('[data-measure="' + svg.dataset.chart + '"]');
      out.classList.add('on');
      out.innerHTML = c.read(hit);
    }

    release() {
      this.shadowRoot.querySelectorAll('.cursor').forEach((l) => { l.setAttribute('x1', -9); l.setAttribute('x2', -9); });
      this.shadowRoot.querySelectorAll('.measure.on').forEach((m) => { m.classList.remove('on'); m.textContent = m.dataset.hint; });
    }

    getCardSize() { return this.def.size; }
    getGridOptions() { return { columns: 12, rows: 'auto', min_columns: 6 }; }
    static getStubConfig() { return {}; }
    static getConfigForm() { return form(); }
  }

  // ---------------------------------------------------------------- Übersicht: sieht aus wie die Karte am iPad

  // Eigener Außenfühler: aus der Karte oder aus den Optionen der Integration. Nur frisch (< 3 h), sonst gilt das Modell.
  const sensorId = (card, r) => (card.config && card.config.sensor) || (r && r.outdoor && r.outdoor.entity);
  function outdoor(card, r) {
    const id = sensorId(card, r), st = id && card.hass ? card.hass.states[id] : null;
    let v = st ? parseFloat(st.state) : NaN;
    const seen = st ? Math.max(Date.parse(st.last_reported || 0) || 0, Date.parse(st.last_updated) || 0) : 0;
    if (isNaN(v) || Date.now() - seen > 3 * 3600 * 1000) return null;
    const a = st.attributes || {};
    if (a.unit_of_measurement === '°F') v = (v - 32) / 1.8;
    return { v, name: card.config.sensor_name || (r.outdoor && r.outdoor.entity === id && r.outdoor.name) || a.friendly_name || 'Außenfühler' };
  }

  function fmText(c) {
    const t = { 0: 'Klar', 1: 'Überwiegend klar', 2: 'Teilweise bewölkt', 3: 'Bedeckt', 45: 'Nebel', 48: 'Nebel mit Reif',
      51: 'Nieselregen', 53: 'Nieselregen', 55: 'Nieselregen', 56: 'Gefrierender Niesel', 57: 'Gefrierender Niesel',
      61: 'Leichter Regen', 63: 'Regen', 65: 'Starker Regen', 66: 'Gefrierender Regen', 67: 'Gefrierender Regen',
      71: 'Leichter Schneefall', 73: 'Schneefall', 75: 'Starker Schneefall', 77: 'Schneegriesel', 80: 'Regenschauer',
      81: 'Regenschauer', 82: 'Heftige Regenschauer', 85: 'Schneeschauer', 86: 'Schneeschauer', 95: 'Gewitter',
      96: 'Gewitter mit Hagel', 99: 'Gewitter mit Hagel' };
    return t[c] || 'Unbekannt';
  }
  function fmIcon(c, day) {
    if (c === 0) return day ? 'mdi:weather-sunny' : 'mdi:weather-night';
    if (c === 1 || c === 2) return day ? 'mdi:weather-partly-cloudy' : 'mdi:weather-night-partly-cloudy';
    if (c === 3) return 'mdi:weather-cloudy';
    if (c === 45 || c === 48) return 'mdi:weather-fog';
    if (c === 66 || c === 67 || c === 56 || c === 57) return 'mdi:weather-snowy-rainy';
    if (c >= 51 && c <= 57) return 'mdi:weather-partly-rainy';
    if (c === 65 || c === 82) return 'mdi:weather-pouring';
    if ((c >= 61 && c <= 67) || (c >= 80 && c <= 82)) return 'mdi:weather-rainy';
    if ((c >= 71 && c <= 77) || c === 85 || c === 86) return 'mdi:weather-snowy';
    if (c >= 96) return 'mdi:weather-hail';
    if (c >= 95) return 'mdi:weather-lightning-rainy';
    return 'mdi:help-circle-outline';
  }

  const OVERVIEW = `<style>
      :host { display: block; } * { box-sizing: border-box; }
      /* Konzentrisch: Karte 28px, Innenabstand 12px -> innere Kacheln 16px */
      ha-card { background: var(--ha-card-background, linear-gradient(170deg, #2B2C30, #18191C 55%, #0D0D0F)); color: #FFFFFF; border: 1px solid rgba(255,255,255,0.10); border-radius: 28px;
        box-shadow: var(--ha-card-box-shadow, inset 0 1px 0 rgba(255,255,255,.06), 0 14px 32px -16px rgba(255,236,214,.22)); padding: 12px; font-family: 'Instrument Sans', -apple-system, 'Helvetica Neue', Helvetica, Arial, sans-serif; overflow: hidden; }
      .mi { --mdc-icon-size: 16px; display: inline-flex; vertical-align: -2px; }
      .top { display: flex; align-items: flex-end; justify-content: space-between; padding: 2px 10px 0; }
      #clock { font-size: 76px; font-weight: 700; line-height: .9; letter-spacing: -0.04em; font-variant-numeric: tabular-nums; }
      .when { text-align: right; padding-bottom: 6px; }
      #date { font-size: 22px; font-weight: 600; letter-spacing: -0.02em; }
      #place { font-size: 17px; color: #59B233; font-weight: 300; font-style: italic; margin-top: 4px; }
      #status { font-size: 13px; color: rgba(255,255,255,0.55); margin-top: 4px; }
      #status.stale { color: #fac740; }
      .now { display: flex; align-items: center; margin-top: 12px; padding: 10px 16px; border-radius: 16px; background: rgba(255,255,255,.03);
        border: 1px solid rgba(255,255,255,0.10); }
      #nIcon { width: 68px; height: 68px; border-radius: 50%; display: flex; align-items: center; justify-content: center; flex: none;
        background: rgba(89,178,51,.12); color: #59B233; }
      #nIcon ha-icon { --mdc-icon-size: 40px; display: flex; }
      .nm { flex: 1; margin-left: 12px; }
      #nTemp { font-size: 56px; font-weight: 700; line-height: 1; letter-spacing: -0.04em; }
      #nText { font-size: 19px; color: rgba(255,255,255,.65); margin-top: 4px; }
      #nSrc { font-size: 14px; color: #59B233; margin-top: 2px; }
      .facts { display: flex; flex-wrap: wrap; width: 360px; }
      .f { width: 50%; padding: 4px 0 4px 14px; border-left: 1px solid rgba(255,255,255,.08); }
      .f .k { font-size: 11.5px; font-weight: 700; color: rgba(255,255,255,0.55); text-transform: uppercase; letter-spacing: .08em; }
      .f .v { font-size: 24px; font-weight: 600; letter-spacing: -0.02em; }
      .f .v small { font-size: 15px; color: rgba(255,255,255,0.55); font-weight: 400; }
      .days { display: flex; margin-top: 12px; }
      .d { flex: 1; margin-left: 12px; padding: 12px 14px; border-radius: 16px; background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,0.10); }
      .d:first-child { margin-left: 0; }
      .d .n { font-size: 21px; font-weight: 700; letter-spacing: -0.02em; }
      .d .n span { font-size: 15px; color: rgba(255,255,255,0.55); font-weight: 400; margin-left: 6px; }
      .d .row { display: flex; align-items: center; margin-top: 6px; }
      .d .i { width: 44px; height: 44px; border-radius: 50%; display: flex; align-items: center; justify-content: center; flex: none;
        background: rgba(89,178,51,.12); color: #59B233; }
      .d .i ha-icon { --mdc-icon-size: 26px; display: flex; }
      .d .t { font-size: 30px; font-weight: 700; letter-spacing: -0.03em; margin-left: 12px; }
      .d .t .min { color: rgba(255,255,255,0.55); font-weight: 400; }
      .d .x { font-size: 16px; color: rgba(255,255,255,0.55); margin-top: 4px; }
      .d .l { font-size: 15px; margin-top: 3px; color: rgba(255,255,255,.65); }
      .d .l b { color: #FFFFFF; font-weight: 600; }
      .rain .mi { color: #6FD6FF; } .sun .mi { color: #59B233; } .snow .mi { color: #cfe3ff; } .wind .mi { color: rgba(255,255,255,.55); }
      .caution { color: #fac740; } .bad { color: #f0544f; }
      #err { font-size: 13px; color: #f0544f; margin-top: 8px; min-height: 0; }
      #err:empty { display: none; }
      /* iPad quer: alles ohne Scrollen auf den Schirm */
      @media (min-width: 761px) and (max-height: 820px) {
        #clock { font-size: 68px; } .now { margin-top: 8px; padding: 6px 16px; } .f { padding: 1px 0 1px 14px; } .days { margin-top: 8px; }
        .d { margin-left: 8px; padding: 8px 14px 9px; } .d .row { margin-top: 3px; } .d .x { margin-top: 2px; } .d .l { margin-top: 1px; }
      }
      @media (max-width: 760px) {
        #clock { font-size: 72px; } .now { flex-wrap: wrap; } .facts { width: 100%; margin-top: 10px; }
        .f { width: 25%; } .days { flex-direction: column; } .d { margin: 10px 0 0; }
      }
    </style>
    <ha-card>
      <div class="top"><div id="clock">--:--</div>
        <div class="when"><div id="date"></div><div id="place"></div><div id="status">Lade Wetter …</div></div></div>
      <div class="now"><div id="nIcon"></div>
        <div class="nm"><div id="nTemp">–</div><div id="nText"></div><div id="nSrc"></div></div>
        <div class="facts">
          <div class="f"><div class="k">Gefühlt</div><div class="v" id="fF">–</div></div>
          <div class="f"><div class="k">Wind</div><div class="v" id="fW">–</div></div>
          <div class="f"><div class="k">Luftfeuchte</div><div class="v" id="fH">–</div></div>
          <div class="f"><div class="k">Böen</div><div class="v" id="fG">–</div></div>
        </div></div>
      <div class="days" id="days"></div>
      <div id="err"></div>
    </ha-card>`;
  const KMH = 3.6;
  const kmh = (v) => (v == null ? '–' : f0(v * KMH));
  const mm = (v) => (v == null ? '–' : String(Math.round(v * 10) / 10).replace('.', ','));
  const gust = (v) => (v == null ? '' : v * KMH >= 60 ? 'bad' : v * KMH >= 40 ? 'caution' : '');
  const setText = (el, t) => { if (el.textContent !== t) el.textContent = t; };
  const setHtml = (el, t) => { if (el.fmHtml !== t) { el.fmHtml = t; el.innerHTML = t; } };

  class FmfotoOverview extends FmfotoCard {
    constructor() {
      super();
      this.shadowRoot.innerHTML = OVERVIEW;
    }

    get hass() { return super.hass; }
    set hass(hass) { super.hass = hass; }

    $(id) { return this.shadowRoot.getElementById(id); }

    connectedCallback() {
      super.connectedCallback();
      clearInterval(this.clock);
      this.clock = setInterval(() => this.tick(), 1000);
      this.tick();
    }

    disconnectedCallback() { clearInterval(this.clock); super.disconnectedCallback(); }

    tick() {
      const n = new Date(), p = (v) => String(v).padStart(2, '0');
      setText(this.$('clock'), p(n.getHours()) + ':' + p(n.getMinutes()));
      setText(this.$('date'), n.toLocaleDateString('de-AT', { weekday: 'long', day: 'numeric', month: 'long' }));
      const r = this.feed && this.feed.report;
      if (!r) return;
      const old = Date.now() / 1000 - r.fetched > 45 * 60, el = this.$('status');
      setText(el, 'Stand ' + time(r.fetched, r.tz) + (old ? ' · offline' : '') + ' · Open-Meteo');
      el.className = old ? 'stale' : '';
    }

    update() {
      const f = this.feed, r = f && f.report;
      if (!f) return;
      setText(this.$('err'), !r && f.error ? f.error : '');
      if (!r) return;
      const c = r.current, own = outdoor(this, r);
      setText(this.$('place'), this.config.name || r.name);
      setHtml(this.$('nIcon'), icon(fmIcon(c.code, c.day)));
      setText(this.$('nTemp'), deg(own ? own.v : c.temp));
      setText(this.$('nSrc'), own ? own.name + ' · Modell ' + deg(c.temp) : '');
      setText(this.$('nText'), fmText(c.code) + (c.mm > 0 ? ' · ' + mm(c.mm) + ' mm' : ''));
      setText(this.$('fF'), deg(c.feels));
      setHtml(this.$('fH'), f0(c.hum) + '<small> %</small>');
      setHtml(this.$('fW'), kmh(c.wind) + '<small> km/h ' + compass(c.dir) + '</small>');
      setHtml(this.$('fG'), kmh(c.gust) + '<small> km/h</small>');
      this.$('fG').className = 'v ' + gust(c.gust);
      const now = Date.now() / 1000, today = date(now, r.tz), tomorrow = date(now + 86400, r.tz), mi = (n) => icon(n, null, 'mi');
      const days = r.days.filter((d) => date(d.t, r.tz) === today || d.t > now).slice(0, 3);
      setHtml(this.$('days'), days.map((d) => {
        const key = date(d.t, r.tz), long = fmt(r.tz, 'wl', { weekday: 'long' }).format(d.t * 1000);
        const short = wday(d.t, r.tz) + ' ' + fmt(r.tz, 'dm', { day: 'numeric', month: 'numeric' }).format(d.t * 1000);
        const verdict = d.line && (/oder/.test(d.line.verdict) ? 'Grenze in Ortshöhe' : d.line.verdict.split(',')[0]);
        return '<div class="d"><div class="n">' + (key === today ? 'Heute' : key === tomorrow ? 'Morgen' : long) + '<span>' + short + '</span></div>' +
          '<div class="row"><div class="i">' + icon(fmIcon(d.code, true)) + '</div><div class="t">' + deg(d.high) + ' <span class="min">' + deg(d.low) + '</span></div></div>' +
          '<div class="x">' + fmText(d.code) + '</div><div class="l rain">' + mi('mdi:water') + ' <b>' + pct(d.pp) + '</b> · ' + mm(d.mm) + ' mm' +
          (d.snow > 0 ? ' · ' + mi('mdi:snowflake') + ' ' + mm(d.snow) + ' cm' : '') + '</div><div class="l wind ' + gust(d.gust) + '">' + mi('mdi:weather-windy') +
          ' Böen bis <b>' + kmh(d.gust) + '</b> km/h</div><div class="l sun">' + mi('mdi:weather-sunset-up') + ' ' + time(d.sunrise, r.tz) + ' – ' + time(d.sunset, r.tz) + '</div>' +
          (d.line ? '<div class="l snow">' + mi('mdi:image-filter-hdr') + ' <b>' + d.line.range.replace(/\./g, '') + '</b> · ' + verdict + '</div>' : '') + '</div>';
      }).join(''));
      this.tick();
    }

    getCardSize() { return 8; }
    getGridOptions() { return { columns: 'full', rows: 'auto' }; }
    static getConfigForm() { return form(['name', 'sensor', 'sensor_name']); }
  }

  // Einstellungen im Karten-Editor von HA
  const FIELDS = {
    entry_id: ['Ort', { config_entry: { integration: 'fmfoto_weather' } }], name: ['Ortsname in der Karte', { text: {} }],
    sensor: ['Anderer Außenfühler', { entity: { domain: 'sensor' } }], sensor_name: ['Name des Fühlers', { text: {} }],
  };
  function form(extra) {
    return {
      schema: ['entry_id'].concat(extra || []).map((name) => ({ name, selector: FIELDS[name][1] })),
      computeLabel: (s) => FIELDS[s.name][0],
    };
  }

  window.customCards = window.customCards || [];
  customElements.define('fmfoto-wetter-uebersicht', FmfotoOverview);
  window.customCards.push({ type: 'fmfoto-wetter-uebersicht', name: 'FMFOTO Wetter: Übersicht', description: 'Uhr, Wetter jetzt und 3 Tage', preview: false });
  Object.keys(CARDS).forEach((key) => {
    const type = 'fmfoto-wetter-' + key;
    customElements.define(type, class extends FmfotoCard {
      get key() { return key; }
      static getConfigForm() { return form(key === 'jetzt' ? ['sensor', 'sensor_name'] : []); }
      get def() { return CARDS[key]; }
    });
    window.customCards.push({ type, name: 'FMFOTO Wetter: ' + CARDS[key].name, description: 'Karte aus der App FMFOTO Weather', preview: false });
  });
})();
