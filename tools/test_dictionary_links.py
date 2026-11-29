import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from build_reader import build, read_published_corpus, transliterate
from dictionary_links import DictionaryLinks, gloss_words

ROOT = Path(__file__).resolve().parents[1]
DICTIONARY = ROOT / 'docs/data/Itelmen_dict.csv'
RULES = Path(__file__).with_name('reader-rules.json')


class DictionaryLinksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rules = dict(sorted(json.loads(RULES.read_text(encoding='utf8')).items(),
                            key=lambda pair: -len(pair[0])))
        cls.matcher = DictionaryLinks(DICTIONARY, lambda form: transliterate(form, rules))

    def test_lexical_gloss_and_close_stem(self):
        self.assertEqual(self.matcher.entries('fifsel', 'fifsel', gloss_words('свистеть'), 'глагол'),
                         {'itl-03297'})
        self.assertEqual(self.matcher.entries('lelexƚ', 'lelexƚ', gloss_words('-сестра'), 'существительное'),
                         {'itl-01387'})
        self.assertEqual(self.matcher.entries('ŋejŋaj', 'ŋejŋaj', gloss_words('хребет'), 'существительное'),
                         {'itl-02034'})

    def test_gloss_distinguishes_short_homographs(self):
        for gloss, entry in [('быть', 'itl-01471'), ('брать', 'itl-01472')]:
            with self.subTest(gloss=gloss):
                self.assertEqual(self.matcher.entries('ƚ', 'ƚ', gloss_words(gloss), 'глагол'), {entry})
        self.assertEqual(self.matcher.entries('ƚ', 'ƚ', gloss_words('PF'), 'глагол'), set())

    def test_public_corpus_counts_each_segment_for_all_articles(self):
        parts = [['ʷqsχa', 'собака', 'ʷqsχa', ''], ['-ʔn', '-PL', '-ʔn', '']]
        segments = [
            dict(id='dog-1', w=[['ʷqsχaʔn', 'n', parts], ['ʷqsχaʔn', 'n', parts]]),
            dict(id='dog-2', w=[['ʷqsχaʔn', '', parts]]),
            dict(id='gloss-1', w=[['ʷkmilwin', 'pro', [['ʷkmi', 'я', 'kəmma', '']]]]),
            dict(id='gloss-2', w=[['kəmma', 'pro', [['kəmma', 'я', 'kəmma', 'itl-00893']]]]),
        ]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'corpus.html'
            path.write_text('<script type="application/json" id="data">'
                            + json.dumps(segments) + '</script>', encoding='utf8')
            build([], DICTIONARY, RULES, path, from_reader=path)
            data = read_published_corpus(path)
            counts = json.loads((path.parent / 'data/examples.json').read_text())
            first_build = path.read_bytes()
            build([], DICTIONARY, RULES, path, from_reader=path)
            self.assertEqual(first_build, path.read_bytes())

        for segment in data[:2]:
            for _, _, morphemes in segment['w']:
                self.assertEqual(morphemes[0][3], ['itl-01154', 'itl-01162'])
                self.assertEqual(morphemes[1][3], [])
        self.assertEqual(counts['itl-01154'], 2)
        self.assertEqual(counts['itl-01162'], 2)
        self.assertIn('itl-03992', data[2]['w'][0][2][0][3])
        self.assertEqual(data[3]['w'][0][2][0][3], ['itl-00893'])

    def test_xml_links_only_lexical_morphemes(self):
        xml = """<document><interlinear-text guid="test"><item type="title" lang="itl">Test</item>
<paragraphs><paragraph><phrases><phrase><item type="segnum">1</item>
<words><word><item type="txt">klelexłčom</item>
<morphemes><morph type="prefix"><item type="txt">k-</item><item type="gls">COM</item></morph>
<morph type="root"><item type="txt">lelexƚ</item><item type="cf">lelexƚ</item>
<item type="gls">сестра</item><item type="msa">n</item></morph>
<morph type="suffix"><item type="txt">-čom</item><item type="gls">быть</item><item type="cf">ƚ</item></morph>
</morphemes></word></words></phrase></phrases></paragraph></paragraphs></interlinear-text></document>"""
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / 'export.xml'
            source.write_text(xml, encoding='utf8')
            path = Path(tmp) / 'site/corpus.html'
            build([source], DICTIONARY, RULES, path)
            parts = read_published_corpus(path)[0]['w'][0][2]
        self.assertEqual([part[3] for part in parts], [[], ['itl-01387'], []])


if __name__ == '__main__':
    unittest.main()
