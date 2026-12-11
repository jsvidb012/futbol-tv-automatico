const competitions = {
  laliga: 'LaLiga', champions: 'Champions League', copa: 'Copa del Rey',
  segunda: 'Segunda Federación Grupo 1', acb: 'Liga ACB', euro: 'Euroliga'
};
const $ = id => document.getElementById(id);
const madrid = 'Europe/Madrid';
const dayFormat = new Intl.DateTimeFormat('sv-SE', {timeZone: madrid, year:'numeric', month:'2-digit', day:'2-digit'});
const dayOf = date => dayFormat.format(date);
const dateAt = day => new Date(day + 'T12:00:00Z');
const longDate = new Intl.DateTimeFormat('es-ES', {timeZone:madrid, weekday:'long', month:'long', day:'numeric'});
const time = new Intl.DateTimeFormat('es-ES', {timeZone:madrid, hour:'2-digit', minute:'2-digit', hourCycle:'h23'});
const local = new Intl.DateTimeFormat('es-ES', {timeZone:madrid, dateStyle:'short', timeStyle:'short'});
const shift = (day, offset) => {
  const d = dateAt(day);
  d.setUTCDate(d.getUTCDate() + offset);
  return dayOf(d);
};
const fold = value => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const read = (key, fallback) => {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
};
const save = (key, value) => {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch {}
};
const el = (tag, cls, value) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (value !== undefined) node.textContent = value;
  return node;
};
function option(select, value, label) {
  const node = el('option', '', label);
  node.value = value;
  select.append(node);
}
let favorites = new Set(read('futbol-tv-favorites', []));
let onlyFavorites = false;
let snapshot = read('futbol-tv-snapshot', {matches:{}, tables:{}, sources:{}});
let offline = false;
let today = dayOf(new Date());
let selected = today;
let view = 'agenda';
let competition = '';
let period = '';
let search = '';
let lastRefresh = 0;
const matchDay = row => row.start ? dayOf(new Date(row.start)) : row.day;
function matchCard(row) {
  const card = el('article','match gut');
  const block = el('div');
  const line = el('div','row');
  const teams = el('div','teams');
  for (const team of [row.home, row.away]) {
    const name = el('span','',team);
    const star = el('button', favorites.has(team) ? 'fav on' : 'fav', favorites.has(team) ? '★' : '☆');
    star.setAttribute('aria-label', 'Favorito: ' + team);
    star.setAttribute('aria-pressed', favorites.has(team));
    star.onclick = () => {
      if (favorites.has(team)) favorites.delete(team); else favorites.add(team);
      save('futbol-tv-favorites', [...favorites]);
      render();
    };
    name.append(star);
    teams.append(name);
  }
  if (row.dateApproximate) card.append(el('div', 'fresh', row.round + ' · Fecha de jornada orientativa'));
  const score = row.score ? row.score.join(' – ') : row.status || (row.start ? time.format(new Date(row.start)) : 'Hora por confirmar');
  line.append(teams, el('span', 'time' + (row.score ? ' res' : ''), score));
  block.append(line, el('div', 'tv' + (row.channels?.length ? '' : ' tbc'), row.channels?.length ? row.channels.join(' · ') : 'Canal por confirmar'));
  card.append(block);
  return card;
}
function renderTable(target, id) {
  if (id === 'copa') {
    target.append(el('p','empty','Eliminación directa. Consulta las rondas y los resultados en Calendario.'));
    return;
  }
  const data = snapshot.tables[id];
  if (!data?.rows.length) {
    target.append(el('p','empty','Clasificación pendiente de una fuente verificada.'));
    return;
  }
  const scroll = el('div','tw gut');
  const table = el('table','st');
  const head = table.createTHead().insertRow();
  data.columns.forEach((value,i) => {
    const th = el('th',i === 1 ? 't' : '',value);
    th.scope = 'col';
    head.append(th);
  });
  const body = table.createTBody();
  for (const row of data.rows.filter(row => fold(row[1]).includes(search))) {
    const tr = body.insertRow();
    row.forEach((value,i) => tr.append(el('td',i === 1 ? 't' : '',value)));
  }
  scroll.append(table);
  target.append(scroll);
}
function render() {
  const target = $('content');
  target.replaceChildren();
  $('datebar').hidden = $('days').hidden = view !== 'agenda';
  $('search').hidden = false;
  $('favorites').hidden = view === 'table';
  $('favorites').setAttribute('aria-pressed', onlyFavorites);
  $('period').hidden = view !== 'calendar';
  $('date').textContent = longDate.format(dateAt(selected));
  $('prev').disabled = selected === today;
  for (const b of $('views').querySelectorAll('button')) b.setAttribute('aria-current', b.dataset.view === view);
  $('competition').replaceChildren();
  if (view === 'agenda') option($('competition'), '', 'Todas las competiciones');
  for (const [id,label] of Object.entries(competitions)) option($('competition'), id,label);
  const picked = competition || (view === 'agenda' ? '' : 'laliga');
  $('competition').value = picked;
  let rows = Object.entries(snapshot.matches).flatMap(([id, list]) => list.map(row => ({...row, competition:id})));
  rows.sort((a,b) => matchDay(a).localeCompare(matchDay(b)) ||
    (a.start ? Date.parse(a.start) : Infinity) - (b.start ? Date.parse(b.start) : Infinity));
  if (view === 'agenda' && !picked) rows.sort((a,b) => Object.keys(competitions).indexOf(a.competition) - Object.keys(competitions).indexOf(b.competition));
  if (picked) rows = rows.filter(row => row.competition === picked);
  if (view === 'agenda') rows = rows.filter(row => !row.dateApproximate);
  $('days').replaceChildren();
  if (view === 'agenda') {
    const first = selected > shift(today, 9) ? selected : today;
    const matchDays = new Set(rows.map(matchDay));
    for (let i=0;i<10;i++) {
      const day = shift(first, i);
      const weekday = dateAt(day).getUTCDay();
      const b = el('button', 'day' + (matchDays.has(day) ? ' has' : '') + ([0,6].includes(weekday) ? ' we' : ''));
      b.setAttribute('aria-label', longDate.format(dateAt(day)));
      if (day === selected) b.setAttribute('aria-current','date');
      b.append(el('span','l','DLMXJVS'[weekday]), el('span','n',Number(day.slice(-2))), el('span','dot'));
      b.onclick = () => { selected = day; render(); };
      $('days').append(b);
    }
    rows = rows.filter(row => matchDay(row) === selected);
  }
  if (view === 'calendar') {
    $('period').replaceChildren();
    option($('period'), '', 'Todas las fechas');
    option($('period'), 'results', 'Resultados históricos');
    for (const month of [...new Set(rows.map(row => matchDay(row)?.slice(0,7)))].filter(Boolean).sort()) {
      option($('period'), month, new Intl.DateTimeFormat('es-ES',{month:'long',year:'numeric',timeZone:madrid}).format(dateAt(month+'-01')));
    }
    $('period').value = period;
    rows = rows.filter(row => !period || (period === 'results' ? row.score : matchDay(row)?.startsWith(period)));
  }
  if (view === 'table') renderTable(target, picked);
  else {
    rows = rows.filter(row => fold(row.home + ' ' + row.away).includes(search)
      && (!onlyFavorites || favorites.has(row.home) || favorites.has(row.away)));
    let last = '';
    for (const row of rows) {
      const label = view === 'agenda' ? competitions[row.competition] : (matchDay(row) ? longDate.format(dateAt(matchDay(row))) : 'Fecha por confirmar');
      if (label !== last) target.append(el('h3', 'cday gut', label));
      last = label;
      target.append(matchCard(row));
    }
    if (!rows.length) target.append(el('p','empty',view === 'agenda' ? 'No hay partidos registrados para este día.' : 'No hay partidos registrados en este periodo.'));
  }
  const feeds = Object.entries(snapshot.sources).filter(([key]) => !picked || key.startsWith(picked + ':') || key === 'tv:guide');
  const failed = feeds.filter(([,feed]) => feed.error).length;
  $('status').textContent = [
    offline ? 'Sin conexión con la publicación.' : '',
    snapshot.checked ? 'Última comprobación: ' + local.format(new Date(snapshot.checked)) : 'Pendiente de la primera actualización.',
    failed ? 'Fuentes con incidencias: ' + failed + '.' : ''
  ].filter(Boolean).join(' ');
  $('sources').replaceChildren();
  const list = el('ul');
  for (const [key,feed] of feeds) {
    const li = el('li');
    const link = el('a','source-link',key === 'tv:guide' ? feed.label : competitions[key.split(':')[0]] + ' · ' + feed.label);
    link.href = feed.url;
    li.append(link, document.createTextNode(feed.updated ? ' · ' + local.format(new Date(feed.updated)) : ' · Sin datos verificados'));
    if (feed.error) li.append(document.createTextNode(' · Actualización pendiente'));
    list.append(li);
  }
  if (feeds.length) {
    const details = el('details');
    details.append(el('summary','','Fuentes y actualizaciones'),list);
    $('sources').append(details);
  }
}
$('views').onclick = event => {
  const value = event.target.dataset.view;
  if (value) { view = value; render(); }
};
$('competition').onchange = event => { competition = event.target.value; period = ''; render(); };
$('period').onchange = event => { period = event.target.value; render(); };
$('search').oninput = event => { search = fold(event.target.value.trim()); render(); };
$('favorites').onclick = () => { onlyFavorites = !onlyFavorites; render(); };
$('help').onclick = () => { $('info').hidden = !$('info').hidden; $('help').setAttribute('aria-expanded', !$('info').hidden); };
$('today').onclick = () => { today = dayOf(new Date()); selected = today; view = 'agenda'; render(); };
$('prev').onclick = () => { if (selected > today) selected = shift(selected,-1); render(); };
$('next').onclick = () => { selected = shift(selected,1); render(); };
async function refresh() {
  lastRefresh = Date.now();
  const current = dayOf(new Date());
  if (current !== today) { today = current; selected = current; }
  try {
    const response = await fetch('data/snapshot.json', {cache:'no-store'});
    if (!response.ok) throw new Error('HTTP ' + response.status);
    const data = await response.json();
    if (!data.matches || !data.tables || !data.sources) throw new Error('Formato desconocido');
    snapshot = data;
    if (data.checked) save('futbol-tv-snapshot', data);
    offline = false;
  } catch { offline = true; }
  render();
}
render();
refresh();
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
setInterval(() => {
  if (!document.hidden && (dayOf(new Date()) !== today || Date.now() - lastRefresh >= 300000)) refresh();
}, 60000);
