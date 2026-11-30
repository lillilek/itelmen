"""Build the static corpus reader from FLEx exports, the dictionary and spelling rules."""
from pathlib import Path
import json, csv, re, argparse, unicodedata
from collections import Counter, defaultdict
import xml.etree.ElementTree as ET
from build_pilot import value
from dictionary_links import DictionaryLinks, FORM_FIELDS, gloss_words, normalize_form


def transliterate(text,rules):
    text=unicodedata.normalize('NFC',text.lower())
    result=''
    i=0
    while i<len(text):
        ch=text[i]
        if ch in 'яёю':
            result+=('j' if i==0 or text[i-1] in 'аеёиоуыэюяәӑ' else 'ʲ')+dict(я='a',ё='o',ю='u')[ch]
            i+=1
            continue
        key=next((k for k in rules if text.startswith(k,i)),None)
        if key:
            result+=rules[key]
            i+=len(key)
        elif 'CYRILLIC' in unicodedata.name(ch,''):
            return ''
        else:
            result+=ch
            i+=1
    return result


POS={'n':'существительное','v':'глагол','adv':'наречие','adj':'прилагательное','pro':'местоимение','interj':'междометие','num':'числительное','conj':'союз','ptcl':'частица','coordconn':'союз','subordconn':'союз','cardnum':'числительное','ordnum':'числительное','pers':'местоимение','relpro':'местоимение'}


def parse_exports(xmls):
    ids=set()
    segments=[]
    for xml in xmls:
        for t in ET.parse(xml).getroot().findall('interlinear-text'):
            guid=t.attrib['guid']
            if guid in ids: raise ValueError('Повтор GUID '+guid)
            ids.add(guid)
            title=next((i.text.strip() for i in t.findall("item[@type='title'][@lang='itl']") if i.text and i.text.strip()),'')
            if not title: raise ValueError('Нет ительменского названия: '+guid)
            title=re.sub(r'^\s*\d+\s*[.)]\s*','',title)
            for p,para in enumerate(t.findall('paragraphs/paragraph'),1):
                for seg in para.findall('phrases/*'):
                    num=value(seg,'segnum')
                    words=[]
                    for w in seg.findall('words/word'):
                        parts=[]
                        previous=''
                        for m in w.findall('morphemes/morph'):
                            form=value(m,'txt') or '?'
                            boundary='=' if previous.endswith('=') or form.startswith('=') else '-'
                            gloss=value(m,'gls')
                            lemma=value(m,'cf')
                            if parts and not previous.endswith(('-','=')) and not form.startswith(('-','=')): form=boundary+form
                            category = False
                            if m.get('type') in ('root','stem'):
                                category = POS.get(value(m,'msa')) or POS.get(value(w,'pos'))
                            parts.append([form,(boundary if parts else '')+(gloss.strip('-=') or '?'),lemma,[],category])
                            previous=form
                        if not parts and not value(w,'punct'):parts=[['?','?','',[],False]]
                        words.append([value(w,'txt') or value(w,'punct'),value(w,'pos'),parts])
                    if not words or not num:raise ValueError('Пустой сегмент '+guid)
                    segments.append(dict(id=guid+'-'+num,t=title,p=p,n=num,w=words,r=value(seg,'gls')))
    return segments


def read_published_corpus(path):
    html = path.read_text(encoding='utf8')
    payload = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
    if not payload:
        raise ValueError(f'В {path} не найдены данные корпуса')
    segments = json.loads(payload[1])
    for segment in segments:
        for _, pos, parts in segment['w']:
            for part in parts:
                if len(part) != 4:
                    continue
                # Legacy exports have neither the FLEx type nor the morpheme's POS.
                previous = part[3]
                lexical = previous or (part[2] and gloss_words(part[1]))
                part.append(POS.get(pos) if lexical else False)
                if isinstance(previous, str) and previous:
                    part.append(previous)
    return segments


def link_segments(segments, dictionary):
    whole_form_witnesses = defaultdict(set)
    categories = defaultdict(set)
    pending = []
    for segment in segments:
        for word, pos, parts in segment['w']:
            root_count = sum(part[4] is not False for part in parts)
            for part in parts:
                category = part[4]
                if category is False:
                    part[3] = []
                    continue
                gloss = gloss_words(part[1])
                lemma = normalize_form(part[2])
                if lemma and category:
                    categories[lemma, gloss].add(category)
                pending.append((part, word if root_count == 1 else '', lemma, gloss, category))

    requests = []
    for part, word, lemma, gloss, category in pending:
        observed = categories[lemma, gloss]
        if category is None and len(observed) == 1:
            category = next(iter(observed))
        key = (lemma, gloss, category)
        if word and lemma and category:
            whole_form_witnesses[key].update(
                dictionary.exact_entries(word, gloss, category, complete_sense=True)
            )
        requests.append((part, word, key))

    for part, word, key in requests:
        _, gloss, category = key
        witnesses = set(whole_form_witnesses[key])
        if word:
            witnesses.update(dictionary.exact_entries(word, gloss, category))
        if len(part) > 5 and part[5] in dictionary.categories:
            witnesses.add(part[5])
        part[3] = sorted(dictionary.entries(part[0], part[2], gloss, category, witnesses))


def write_corpus(segments, labels, output):
    if not segments:
        raise ValueError('Нет сегментов корпуса')
    if len({s['id'] for s in segments})!=len(segments):raise ValueError('Повтор ID сегмента')
    counts=defaultdict(int)
    multiple = set()
    for seg in segments:
        entries = set()
        for _, _, parts in seg['w']:
            for part in parts:
                entries.update(part[3])
                if len(part[3]) > 1:
                    multiple.update(part[3])
        for entry in entries:
            counts[entry] += 1
    payload = json.dumps(segments, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    entry_labels = json.dumps({entry: labels[entry] for entry in sorted(multiple)}, ensure_ascii=False)
    dialects = Path(__file__).with_name('text-dialects.json').read_text(encoding='utf8')
    page = Path(__file__).with_name('reader.html').read_text(encoding='utf8')
    page = page.replace('CORPUS_LINK_LABELS', entry_labels.replace('<', '\\u003c'))
    page = page.replace('CORPUS_DIALECTS', dialects.replace('<', '\\u003c'))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page.replace('CORPUS_PAYLOAD', payload), encoding='utf8')
    (output.parent/'data').mkdir(exist_ok=True)
    (output.parent/'data/examples.json').write_text(json.dumps(counts, sort_keys=True),encoding='utf8')
    write_statistics(segments, output.parent / 'data/corpus-statistics.json')


def write_statistics(segments, output):
    by_text = defaultdict(lambda: {'tokens': 0, 'lemmas': Counter(), 'glosses': Counter()})
    for segment in segments:
        if not (title := segment.get('t')):
            continue
        stats = by_text[title]
        for _, _, parts in segment['w']:
            if not parts:
                continue
            stats['tokens'] += 1
            lemmas = {normalize_form(part[2]) for part in parts if part[4] is not False}
            glosses = {unicodedata.normalize('NFC', part[1].strip(' -=')) for part in parts}
            stats['lemmas'].update(lemmas - {'', '?'})
            stats['glosses'].update(glosses - {'', '?'})
    output.write_text(json.dumps(by_text, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n',
                      encoding='utf8')


def write_glossary(segments, output):
    tags={m[1].lstrip('-=') for s in segments for w in s['w'] for m in w[2] if re.match('[A-Z0-9]',m[1].lstrip('-='))}
    glossary=output.parent/'data/glossary.csv'
    descriptions={}
    if glossary.exists():
        with glossary.open(encoding='utf-8-sig',newline='') as f:
            tables=csv.DictReader(f)
            if tables.fieldnames!=['глосса','пояснение']: raise ValueError('Проверьте заголовки glossary.csv')
            for row in tables:
                if row['глосса'] in descriptions: raise ValueError('Повтор глоссы: '+row['глосса'])
                descriptions[row['глосса']]=row['пояснение']
    with glossary.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(['глосса','пояснение'])
        writer.writerows((tag,descriptions.get(tag,'')) for tag in sorted(tags|descriptions.keys()))


def build(xmls, dictionary, rule_file, output, *, from_reader=None):
    rules = dict(sorted(json.loads(rule_file.read_text(encoding='utf8')).items(), key=lambda kv: -len(kv[0])))
    matcher = DictionaryLinks(dictionary, lambda form: transliterate(form, rules))
    segments = read_published_corpus(from_reader) if from_reader else parse_exports(xmls)
    link_segments(segments, matcher)
    write_corpus(segments, matcher.labels, output)
    if not from_reader:
        write_glossary(segments, output)
    print(len(segments), 'segments,',
          sum(bool(m[3]) for s in segments for w in s['w'] for m in w[2]), 'linked roots')


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    for arg in ['dictionary','rules','output']:cli.add_argument(arg,type=Path)
    cli.add_argument('xml',type=Path,nargs='*')
    cli.add_argument('--from-reader', type=Path, help='Reindex a previously built corpus page')
    args=cli.parse_args()
    if bool(args.xml) == bool(args.from_reader):
        cli.error('provide FLEx XML files or --from-reader')
    build(args.xml,args.dictionary,args.rules,args.output,from_reader=args.from_reader)
