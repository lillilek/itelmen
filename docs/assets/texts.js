'use strict';
(() => {
  const get = id => document.getElementById(id);
  const anchor = text => '#text-' + text.number;
  const recordingOf = text => 'Запись ' + text.recordedBy + ', ' + text.recordedWhen;
  get('text-brand').innerHTML = SiteUI.brand('texts');
  SiteUI.footer('texts');
  SiteUI.observe();

  const node = (tag, text) => {
    const element = document.createElement(tag);
    element.textContent = text;
    return element;
  };
  const status = get('text-status');
  const index = get('texts');
  const reader = get('text-reader');
  const heading = get('reading-title');
  const corpus = get('reading-corpus');

  const load = file => fetch('data/' + file).then(response => {
    if (!response.ok) throw Error(response.status);
    return response.json();
  });
  Promise.all([load('texts.json'), load('text-dialects.json')]).then(([texts, dialects]) => {
    const dialectOf = text => dialects.labels[dialects.texts[text.corpusTitle]] || '';
    const byNumber = new Map(texts.map(text => [text.number, text]));
    get('text-list').replaceChildren(...texts.map(text => {
      const item = document.createElement('li');
      const link = node('a', text.ruTitle);
      link.href = anchor(text);
      const original = node('span', text.itlTitle);
      original.lang = 'itl';
      const source = node('small', ['№ ' + text.number, dialectOf(text)].filter(Boolean).join(' · '));
      item.append(link, original, source, node('small', recordingOf(text)));
      return item;
    }));
    status.hidden = true;

    function render(focus) {
      const match = location.hash.match(/^#text-(\d+)(-ru)?$/);
      const text = match && byNumber.get(Number(match[1]));
      index.hidden = Boolean(text);
      reader.hidden = !text;
      if (!text) {
        document.title = 'Ительменский язык · Тексты';
        if (focus) get('texts-title').focus({preventScroll: true});
        window.scrollTo(0, 0);
        return;
      }
      document.title = text.ruTitle + ' · Ительменский язык';
      heading.textContent = text.ruTitle;
      get('reading-original-title').textContent = text.itlTitle;
      get('reading-source-number').textContent = 'Текст № ' + text.number + '.';
      get('reading-recording').textContent = recordingOf(text);
      const details = get('reading-metadata');
      details.textContent = dialectOf(text);
      details.hidden = !details.textContent;
      corpus.href = 'corpus.html?' + new URLSearchParams({scope: text.corpusTitle});
      get('reading-itl').replaceChildren(...text.itl.map(paragraph => node('p', paragraph)));
      get('reading-ru').replaceChildren(...text.ru.map(paragraph => node('p', paragraph)));
      get('reading-translation-link').href = anchor(text) + '-ru';
      get('reading-original-link').href = anchor(text);
      if (match[2]) {
        const translation = get('ru-reading-heading');
        if (focus) translation.focus({preventScroll: true});
        translation.scrollIntoView({block: 'start'});
      } else {
        if (focus) heading.focus({preventScroll: true});
        window.scrollTo(0, 0);
      }
    }

    window.addEventListener('hashchange', () => render(true));
    render(false);
  }).catch(() => {
    status.textContent = 'Не удалось загрузить тексты.';
  });
})();
