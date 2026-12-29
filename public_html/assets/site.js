const get = (id) => document.getElementById(id);
const page = document.body.dataset.page;
const base = document.body.dataset.base;
const catalogRepo = 'https://github.com/TaterTotterson/Tater-Wake-Words';
const formats = {
  bundle: { label: 'Tater / Home Assistant bridge', short: 'Wake bundle', note: 'Paste this wake bundle link into the wake-word settings in Tater or the Home Assistant bridge.' },
  esphome: { label: 'ESPHome', short: 'ESPHome', note: 'Use this microWakeWord manifest link in your ESPHome configuration.' },
};

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text) element.textContent = text;
  return element;
}

function waveMark() {
  const mark = node('span', 'row-icon wave-icon');
  mark.setAttribute('aria-hidden', 'true');
  return mark;
}

async function load(name) {
  const response = await fetch(base + 'data/' + name + '.json', { cache: 'no-cache' });
  if (!response.ok) throw new Error('Could not load ' + name);
  return response.json();
}

const languageNames = new Intl.DisplayNames(['en'], { type: 'language' });
function languageName(code) {
  try { return languageNames.of(code) || code; }
  catch { return code; }
}

function languageLabel(codes) {
  return codes.length ? codes.map(languageName).join(', ') : 'Language not specified';
}

function phraseKey(text) {
  return text.normalize('NFKC').toLocaleLowerCase()
    .replace(/['’ʼ]/gu, '').replace(/[^\p{L}\p{M}\p{N}]+/gu, ' ').trim();
}

function noteWithLink(container, message, target, label) {
  const paragraph = node('p', 'list-note', message + ' ');
  const link = node('a', '', label);
  link.href = target;
  paragraph.append(link);
  container.replaceChildren(paragraph);
}

function qualityMetrics(metrics) {
  const list = node('dl', 'quality-metrics');
  for (const { label, value } of metrics) {
    const row = node('div');
    row.append(node('dt', '', label), node('dd', '', value));
    list.append(row);
  }
  return list;
}

function qualityModel(model) {
  const card = node('article', 'quality-model');
  const heading = node('div', 'quality-model-heading');
  const rating = node('span', 'chip quality-rating', model.rating);
  rating.dataset.rating = model.rating;
  heading.append(node('h5', '', model.label), rating);
  card.append(heading);
  const metrics = Array.isArray(model.metrics)
    ? model.metrics.filter((metric) => typeof metric?.label === 'string' && typeof metric.value === 'string')
    : [];
  if (metrics.length) card.append(qualityMetrics(metrics.slice(0, 4)));
  if (metrics.length > 4) {
    const more = node('details');
    more.append(node('summary', 'text-link', 'More metrics'), qualityMetrics(metrics.slice(4)));
    card.append(more);
  }
  return card;
}

async function initCatalog() {
  const results = get('results');
  let catalog;
  try { catalog = await load('catalog'); }
  catch {
    noteWithLink(results, 'The catalog couldn’t load.', catalogRepo, 'Browse it on GitHub');
    return;
  }

  const words = catalog.words;
  const wordsById = new Map(words.map((word) => [word.id, word]));
  const search = get('search');
  const device = get('device');
  const language = get('language');
  const versionGroup = get('versions');
  const format = get('format');
  const listPanel = document.querySelector('[data-catalog-list]');
  const detail = document.querySelector('[data-word-detail]');
  const hero = document.querySelector('.hero');
  const badge = document.querySelector('[data-catalog-count]');
  const copyStatus = get('copy-status');
  const qualityPanel = get('quality-panel');
  const qualityStatus = get('quality-status');
  const qualityOverall = get('quality-overall');
  const qualityModels = get('quality-models');
  const pageSize = 12;
  let pageIndex = 0;
  let opened = null;
  let versionIndex = 0;
  let lastWord = null;
  let qualityRequest;

  badge.textContent = words.length.toLocaleString() + ' phrases';
  badge.hidden = false;
  const codes = new Set(words.flatMap((word) => word.versions.flatMap((version) => version.languages)));
  for (const code of [...codes].sort((a, b) => languageName(a).localeCompare(languageName(b)))) {
    language.add(new Option(languageName(code), code));
  }
  if (words.some((word) => word.versions.some((version) => !version.languages.length))) {
    language.add(new Option('Language not specified', 'unspecified'));
  }

  function matchesFilters(version) {
    return (device.value === 'any' || version.links[device.value])
      && (language.value === 'any' || (language.value === 'unspecified' ? !version.languages.length : version.languages.includes(language.value)));
  }

  function renderList() {
    const query = phraseKey(search.value);
    const found = words.map((word) => [word, word.versions.find(matchesFilters)])
      .filter(([word, version]) => version && (!query || phraseKey(word.label).includes(query) || word.id.includes(query)));
    pageIndex = Math.max(0, Math.min(pageIndex, Math.ceil(found.length / pageSize) - 1));
    const start = pageIndex * pageSize;
    const rows = found.slice(start, start + pageSize).map(([word, compatible]) => {
      const button = node('button', 'result-row');
      button.type = 'button';
      button.dataset.word = word.id;
      const copy = node('span');
      copy.append(node('strong', 'strong-label', word.label), node('span', 'row-subtitle',
        languageLabel(compatible.languages) + ' · ' + word.versions.length + (word.versions.length === 1 ? ' version' : ' versions')));
      const tail = node('span', 'row-tail');
      const available = Object.keys(compatible.links).map((type) => formats[type].short).join(' + ');
      const arrow = node('span', 'row-arrow', '›');
      arrow.setAttribute('aria-hidden', 'true');
      tail.append(node('span', 'chip', available), arrow);
      button.append(waveMark(), copy, tail);
      return button;
    });
    results.replaceChildren(...(rows.length ? rows : [node('p', 'list-note', 'No matching phrases. Try a different word, setup, or language.')]));
    get('paging').hidden = found.length === 0;
    get('result-count').textContent = found.length === 0 ? '' :
      (start + 1) + '–' + Math.min(start + pageSize, found.length) + ' of ' + found.length.toLocaleString() + ' phrases';
    get('previous').disabled = pageIndex === 0;
    get('next').disabled = start + pageSize >= found.length;
  }

  function renderInstall() {
    const selected = opened.versions[versionIndex];
    const type = format.value;
    get('install-url').value = selected.links[type];
    get('format-note').textContent = formats[type].note;
    get('open-link').href = selected.links[type];
    copyStatus.textContent = '';
  }

  async function renderQuality(pack) {
    qualityRequest?.abort();
    qualityPanel.hidden = !pack.qualityUrl;
    qualityOverall.hidden = true;
    qualityModels.replaceChildren();
    if (!pack.qualityUrl) return;

    qualityRequest = new AbortController();
    const { signal } = qualityRequest;
    get('quality-link').href = pack.qualityUrl;
    qualityStatus.textContent = 'Loading quality report…';
    try {
      const response = await fetch(pack.qualityUrl, { signal, credentials: 'omit' });
      if (!response.ok) throw new Error('Could not load quality report');
      const report = await response.json();
      if (signal.aborted) return;
      if (report?.schema_version !== 1 || report.source !== 'trainer_validation'
          || typeof report.overall !== 'string' || !Array.isArray(report.models)) {
        throw new Error('Invalid quality report');
      }
      const models = report.models.filter((model) => typeof model?.label === 'string' && typeof model.rating === 'string');
      if (!models.length) throw new Error('Quality report has no models');
      qualityOverall.textContent = 'Overall · ' + report.overall;
      qualityOverall.dataset.rating = report.overall;
      qualityOverall.hidden = false;
      qualityModels.replaceChildren(...models.map(qualityModel));
      qualityStatus.textContent = '';
    } catch {
      if (!signal.aborted) qualityStatus.textContent = 'The quality report couldn’t load.';
    }
  }

  function selectVersion(index, preferredFormat) {
    versionIndex = index;
    const pack = opened.versions[index];
    const links = pack.links;
    const options = Object.keys(formats).filter((type) => links[type]);
    format.replaceChildren(...options.map((type) => new Option(formats[type].label, type)));
    if (options.includes(preferredFormat)) format.value = preferredFormat;
    renderInstall();
    renderQuality(pack);
  }

  function renderDetail(word, focus = false) {
    opened = word;
    lastWord = word.id;
    hero.hidden = true;
    listPanel.hidden = true;
    detail.hidden = false;
    get('word-title').textContent = word.label;
    get('word-summary').textContent = word.versions.length + (word.versions.length === 1 ? ' published version' : ' published versions');
    const chosen = Math.max(0, word.versions.findIndex(matchesFilters));
    versionGroup.replaceChildren(...word.versions.map((pack, index) => {
      const row = node('label', 'version-option');
      const input = node('input');
      input.type = 'radio';
      input.name = 'word-version';
      input.value = String(index);
      input.checked = index === chosen;
      const title = node('span');
      const description = [
        languageLabel(pack.languages),
        Object.keys(pack.links).map((type) => formats[type].short).join(' + '),
        ...pack.engines.filter((engine) => engine === 'Wake boundary' || engine === 'On-device wake verifier'),
      ].filter(Boolean).join(' · ');
      title.append(node('strong', 'strong-label', 'Catalog V' + pack.generation + (pack.revision ? ' · Model revision ' + pack.revision : '')),
                   node('span', 'row-subtitle', description));
      row.append(input, title);
      if (index === chosen) row.append(node('span', 'chip recommended', 'Recommended'));
      row.dataset.index = String(index);
      return row;
    }));
    selectVersion(chosen, device.value);
    if (focus) get('back').focus();
  }

  function renderFromUrl(focus = false) {
    const url = new URL(window.location.href);
    const word = wordsById.get(url.searchParams.get('word'));
    if (word) { renderDetail(word, focus); return; }
    if (url.searchParams.has('word')) {
      url.searchParams.delete('word');
      history.replaceState({}, '', url);
    }
    opened = null;
    qualityRequest?.abort();
    hero.hidden = false;
    detail.hidden = true;
    listPanel.hidden = false;
    renderList();
    if (focus) {
      const row = Array.from(results.querySelectorAll('[data-word]')).find((element) => element.dataset.word === lastWord);
      (row ?? search).focus();
    }
  }

  function applyFilters() { pageIndex = 0; renderList(); }
  search.addEventListener('input', applyFilters);
  device.addEventListener('change', applyFilters);
  language.addEventListener('change', applyFilters);
  document.querySelector('.filters').addEventListener('submit', (event) => { event.preventDefault(); applyFilters(); });
  get('previous').addEventListener('click', () => { pageIndex--; renderList(); (get('previous').disabled ? get('next') : get('previous')).focus(); });
  get('next').addEventListener('click', () => { pageIndex++; renderList(); (get('next').disabled ? get('previous') : get('next')).focus(); });
  results.addEventListener('click', (event) => {
    const word = wordsById.get(event.target.closest('[data-word]')?.dataset.word);
    if (!word) return;
    const url = new URL(window.location.href);
    url.searchParams.set('word', word.id);
    history.pushState({ catalogOpen: true }, '', url);
    renderDetail(word, true);
  });
  get('back').addEventListener('click', () => {
    if (history.state?.catalogOpen) { history.back(); return; }
    const url = new URL(window.location.href);
    url.searchParams.delete('word');
    history.replaceState({}, '', url);
    renderFromUrl(true);
  });
  window.addEventListener('popstate', () => renderFromUrl(true));
  versionGroup.addEventListener('change', (event) => {
    if (event.target instanceof HTMLInputElement) selectVersion(Number(event.target.value), format.value);
  });
  format.addEventListener('change', renderInstall);
  get('copy-link').addEventListener('click', async () => {
    const input = get('install-url');
    try { await navigator.clipboard.writeText(input.value); copyStatus.textContent = 'Link copied'; }
    catch { input.focus(); input.select(); copyStatus.textContent = 'Link selected. Copy it from the field.'; }
  });
  renderFromUrl();
}

const states = {
  queued: ['Queued', 'Waiting for a trainer', '◷'],
  progress: ['In progress', 'Picked up by the trainer', '⟲'],
  attention: ['Needs attention', 'See the request for details', '!'],
  available: ['Available', 'Published by the trainer', '✓'],
  closed: ['Closed', 'See the request for details', '–'],
};
const activeStates = ['progress', 'queued', 'attention'];

async function initRequests() {
  const container = get('requests');
  const checked = get('checked-at');
  let lastSnapshot = null;
  let inFlight = false;

  function makeRow(request) {
    const [name, description, symbol] = states[request.status] ?? states.closed;
    const issue = catalogRepo + '/issues/' + request.number;
    const row = node('div', 'request-row');
    const copy = node('div');
    const link = node('a', 'strong-label request-phrase', request.phrase);
    link.href = issue;
    copy.append(link, node('p', 'row-subtitle', description + ' · #' + request.number));
    const tail = node('div', 'request-tail');
    const tag = node(request.wordId ? 'a' : 'span', 'status ' + request.status);
    if (request.wordId) tag.href = base + 'index.html?word=' + encodeURIComponent(request.wordId);
    const icon = node('span', 'status-symbol', symbol);
    icon.setAttribute('aria-hidden', 'true');
    tag.append(icon, document.createTextNode(' ' + name));
    tail.append(tag);
    row.append(waveMark(), copy, tail);
    return row;
  }

  async function refresh() {
    if (document.hidden || inFlight) return;
    inFlight = true;
    try {
      const snapshot = await load('requests');
      if (lastSnapshot !== snapshot.checkedAt) {
        const active = snapshot.requests.filter((request) => activeStates.includes(request.status));
        const published = snapshot.requests.filter((request) => !activeStates.includes(request.status)).slice(0, 20);
        const list = [...active, ...published].map(makeRow);
        container.replaceChildren(...(list.length ? list : [node('p', 'list-note', 'No requests in this snapshot.')]));
        lastSnapshot = snapshot.checkedAt;
      }
      const localTime = new Date(snapshot.checkedAt);
      checked.textContent = Number.isNaN(localTime.valueOf()) ? 'GitHub snapshot' : 'Synced ' +
        new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(localTime);
    } catch {
      checked.textContent = lastSnapshot ? 'Couldn’t refresh · showing the last snapshot' : 'Status unavailable';
      if (!lastSnapshot) noteWithLink(container, 'The request tracker couldn’t load.', catalogRepo + '/issues', 'View requests on GitHub');
    } finally {
      inFlight = false;
    }
  }
  refresh();
  window.setInterval(refresh, 60000);
  document.addEventListener('visibilitychange', refresh);
}

if (page === 'catalog') initCatalog();
if (page === 'requests') initRequests();
