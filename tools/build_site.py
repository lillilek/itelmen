"""Rebuild the local reader. python tools/build_site.py (from any directory)."""
from pathlib import Path
import csv,json,shutil,re,argparse
from build_reader import build,transliterate,FORM_FIELDS

PAGES = {
    'home.html': 'index.html',
    'dictionary.html': 'dictionary.html',
    'glossary.html': 'glossary.html',
    'texts.html': 'texts.html',
    'statistics.html': 'statistics.html',
    'texts-data.json': 'data/texts.json',
    'text-dialects.json': 'data/text-dialects.json',
    'home.css': 'assets/home.css',
    'see-app.js': 'assets/app.js',
    'dict-shared.js': 'assets/shared.js',
    'site-ui.js': 'assets/site-ui.js',
    'site-ui.css': 'assets/site-ui.css',
    'glossary.js': 'assets/glossary.js',
    'texts.js': 'assets/texts.js',
    'statistics.js': 'assets/statistics.js',
    'statistics.css': 'assets/statistics.css',
}


def copy_templates(out):
    work = Path(__file__).resolve().parent
    (out / 'assets').mkdir(parents=True, exist_ok=True)
    (out / 'data').mkdir(exist_ok=True)
    for source, target in PAGES.items():
        shutil.copy2(work / source, out / target)


def write_dictionary_search(source, target):
    text = source.read_text(encoding='utf8')
    start = text.index('const DICT_FIELDS = ') + len('const DICT_FIELDS = ')
    end = text.index(';', start)
    fields = json.loads(text[start:end])
    fields.append(dict(id='lat', label='латиница', keys=[field+' (латиница)' for field in FORM_FIELDS],
                       word=True, default=True))
    target.write_text(text[:start]+json.dumps(fields, ensure_ascii=False)+text[end:], encoding='utf8')


def package(root,out,dictionary):
    work=Path(__file__).resolve().parent
    (out/'data').mkdir(parents=True,exist_ok=True)
    shutil.copytree(root/'assets',out/'assets',dirs_exist_ok=True)
    copy_templates(out)
    write_dictionary_search(root / 'assets/search.js', out / 'assets/search.js')
    rules=work/'reader-rules.json'
    mapping=dict(sorted(json.loads(rules.read_text(encoding='utf8')).items(),key=lambda kv:-len(kv[0])))
    with dictionary.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        head=[h.lower() for h in reader.fieldnames if h and h.lower() not in {'ссылка','буквы без правила','лемма flex (точное совпадение)'}]
        rows=[{k.lower():v for k,v in row.items() if k and k.lower() in head} for row in reader]
    for r in rows:
        for k in FORM_FIELDS:r[k+' (латиница)']=transliterate(r[k],mapping)
    csvfile=out/'data/Itelmen_dict.csv'
    with csvfile.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=head);writer.writeheader();writer.writerows(rows)
    build(sorted((root/'.private/texts').glob('*.xml')),csvfile,rules,out/'corpus.html')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parent.parent)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--dictionary',type=Path)
    a=parser.parse_args()
    package(a.root,a.output or a.root/'dist',a.dictionary or a.root/'.private/dictionary-source.csv')
