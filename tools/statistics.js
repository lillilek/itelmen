'use strict';
(() => {
  const get = id => document.getElementById(id);
  get('stats-brand').innerHTML = SiteUI.brand('statistics');
  SiteUI.footer('statistics');
  SiteUI.observe();

  const content = get('stats-content');
  const status = get('stats-status');
  const left = get('stats-left');
  const right = get('stats-right');
  const query = get('stats-query');
  const order = get('stats-order');
  const more = get('stats-more');
  const rowLimit = 60;
  const integer = new Intl.NumberFormat('ru');
  const decimal = new Intl.NumberFormat('ru', {minimumFractionDigits: 1, maximumFractionDigits: 1});
  const collator = new Intl.Collator('ru', {numeric: true});
  const normalize = value => value.normalize('NFC').trim().toLowerCase();
  const frequency = (count, tokens) => tokens ? 1000 * count / tokens : 0;
  let shown = rowLimit;
  SiteUI.keyboard(query);

  function element(tag, className, value) {
    const node = document.createElement(tag);
    node.className = className;
    node.textContent = value;
    return node;
  }

  function summarize(name, texts) {
    const view = {name, tokens: 0, titles: [], lemmas: new Map(), glosses: new Map()};
    for (const [title, text] of texts) {
      view.titles.push(title);
      view.tokens += text.tokens;
      for (const kind of ['lemmas', 'glosses']) {
        const totals = view[kind];
        for (const [term, count] of Object.entries(text[kind])) {
          totals.set(term, (totals.get(term) || 0) + count);
        }
      }
    }
    return view;
  }

  function resultCell(count, rate, scale) {
    const cell = document.createElement('td');
    const bar = element('span', 'stats-bar', '');
    bar.style.setProperty('--bar-width', (100 * rate / scale) + '%');
    bar.setAttribute('aria-hidden', 'true');
    cell.append(element('strong', 'stats-count', integer.format(count)),
      element('small', 'stats-rate', decimal.format(rate) + ' на 1000'), bar);
    return cell;
  }

  async function load(file) {
    const response = await fetch('data/' + file);
    if (!response.ok) throw Error(response.status);
    return response.json();
  }

  Promise.all([load('corpus-statistics.json'), load('text-dialects.json')]).then(([stats, dialects]) => {
    const byText = Object.entries(stats);
    const views = new Map([['all', summarize('Весь корпус', byText)]]);
    const subgroupLabels = Object.assign({}, ...Object.values(dialects.groups));
    for (const [code, label] of Object.entries(dialects.labels)) {
      const subgroups = dialects.groups[code] || {};
      const texts = byText.filter(([title]) => {
        const group = dialects.texts[title];
        return group === code || Object.hasOwn(subgroups, group);
      });
      if (texts.length) views.set(code, summarize(subgroupLabels[code] || label, texts));
    }
    for (const select of [left, right]) {
      for (const [code, view] of views) select.add(new Option(view.name, code));
    }
    left.value = views.has('south') ? 'south' : 'all';
    right.value = views.has('sedanka') ? 'sedanka' : 'all';

    function render() {
      const mode = content.querySelector('[name="stats-mode"]:checked').value;
      const first = views.get(left.value);
      const second = views.get(right.value);
      const needle = normalize(query.value);
      const sort = order.value;
      get('stats-term').textContent = mode === 'lemmas' ? 'Лемма' : 'Глосса';
      get('stats-overlap').hidden = !first.titles.some(title => second.titles.includes(title));
      for (const [side, group] of [['left', first], ['right', second]]) {
        get('stats-' + side + '-label').textContent = group.name;
        get('stats-' + side + '-size').textContent = integer.format(group.tokens) + ' словоформ';
      }

      const terms = new Set([...first[mode].keys(), ...second[mode].keys()]);
      const rows = [...terms].map(term => {
        const a = first[mode].get(term) || 0;
        const b = second[mode].get(term) || 0;
        return {term, a, b, left: frequency(a, first.tokens), right: frequency(b, second.tokens)};
      });
      const scale = rows.reduce((max, row) => Math.max(max, row.left, row.right), 1);
      const matches = rows.filter(row => normalize(row.term).includes(needle));
      matches.sort((a, b) => (sort === 'term' ? 0 : b[sort] - a[sort])
        || collator.compare(a.term, b.term));

      const fragment = document.createDocumentFragment();
      for (const row of matches.slice(0, shown)) {
        const tr = document.createElement('tr');
        const term = element('th', 'stats-term', row.term);
        term.scope = 'row';
        if (mode === 'lemmas') term.lang = 'itl';
        tr.append(term, resultCell(row.a, row.left, scale), resultCell(row.b, row.right, scale));
        fragment.append(tr);
      }
      get('stats-rows').replaceChildren(fragment);
      status.textContent = matches.length
        ? 'Показано ' + integer.format(Math.min(shown, matches.length)) + ' из ' + integer.format(matches.length)
        : 'Совпадений нет.';
      more.hidden = shown >= matches.length;
    }

    content.addEventListener('input', () => {
      shown = rowLimit;
      render();
    });
    more.addEventListener('click', () => {
      shown += rowLimit;
      render();
    });
    render();
    content.hidden = false;
  }).catch(() => {
    status.textContent = 'Не удалось загрузить статистику корпуса.';
  });
})();
