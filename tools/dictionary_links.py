"""Match lexical glosses and stems to all compatible dictionary articles."""

import csv
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

STEM_FIELDS = ('слово', 'фонетический вариант', 'северный диалектный вариант')
FORM_FIELDS = (*STEM_FIELDS, 'инфинитив', 'множественное число', 'общее число')
SPELLING = str.maketrans({
    'ł': 'ƚ', 'ә': 'ə', '’': 'ʼ', "'": 'ʼ', 'ʹ': 'ʼ',
    '̊': 'ʷ', '˚': 'ʷ', '°': 'ʷ',
})
VOWELS = frozenset('aeiouəăŏǎŭ')
NEAR_CONSONANTS = {
    frozenset(pair) for pair in (
        ('s', 'z'), ('n', 'nʲ'), ('n', 'ŋ'), ('m', 'n'),
        ('l', 'lʲ'), ('l', 'ƚ'), ('lʲ', 'ƚ'),
        ('x', 'χ'), ('k', 'q'), ('t', 'd'), ('f', 'w'), ('g', 'w'),
    )
}
RUSSIAN_WORD = re.compile(r'[а-я]+')
SENSE_SEPARATOR = re.compile(r'[,;\n]|\d+\)')
PERSONAL_PRONOUNS = frozenset({'я', 'мы', 'ты', 'вы', 'он', 'она', 'они'})
ADJECTIVE_ENDINGS = ('ый', 'ий', 'ой', 'ая', 'яя', 'ое', 'ее', 'ые', 'ие')


def normalize_form(text):
    return unicodedata.normalize('NFC', text.casefold()).translate(SPELLING).strip(' \t-=')


def gloss_words(text):
    return tuple(RUSSIAN_WORD.findall(text.casefold().replace('ё', 'е')))


def meanings(text, category):
    # Parenthetical qualifiers should not create new senses of their own.
    for sense in SENSE_SEPARATOR.split(re.sub(r'\([^)]*\)', '', text)):
        words = gloss_words(sense)
        if words:
            yield words
        if len(words) > 1 and words[0] in PERSONAL_PRONOUNS:
            yield words[1:]
        if category == 'существительное' and len(words) == 2 and words[0].endswith(ADJECTIVE_ENDINGS):
            yield words[1:]


def stem_shape(form):
    if not all(letter.isalpha() or unicodedata.combining(letter) for letter in form):
        return 0, ()
    letters = re.findall(r'.[ʲʼ]?', form.replace('ʷ', ''))
    return len(letters), tuple(letter for letter in letters if letter not in VOWELS)


def similar_stems(left, right):
    left_length, left_consonants = left
    right_length, right_consonants = right
    if max(left_length, right_length) < 4 or len(left_consonants) < 2:
        return False
    if len(left_consonants) != len(right_consonants):
        return False
    differences = [frozenset((a, b)) for a, b in zip(left_consonants, right_consonants) if a != b]
    if not differences:
        return True
    if len(differences) != 1:
        return False
    # Two matching consonants suffice for a close substitution; otherwise require three.
    return len(left_consonants) >= 4 or (
        len(left_consonants) == 3 and differences[0] in NEAR_CONSONANTS
    )


class DictionaryLinks:
    def __init__(self, dictionary, transliterate, reviewed=None):
        self.stems = defaultdict(list)
        self.exact = defaultdict(set)
        self.exact_senses = defaultdict(set)
        self.categories = {}
        self.labels = {}
        self.reviewed = {}
        with dictionary.open(encoding='utf-8-sig', newline='') as stream:
            for row in csv.DictReader(stream):
                entry = row['id статьи']
                category = row['часть речи'].strip().casefold()
                self.categories[entry] = category
                self.labels[entry] = (row['слово'], ' '.join(row['толкование'].split()))
                senses = set(meanings(row['толкование'], category))
                prefixes = {sense[:length] for sense in senses for length in range(1, len(sense) + 1)}
                forms = {}
                for field in FORM_FIELDS:
                    latin = row.get(field + ' (латиница)') or transliterate(row.get(field, ''))
                    forms[field] = {form for part in re.split('[;,]', latin)
                                    if (form := normalize_form(part))}
                stems = set().union(*(forms[field] for field in STEM_FIELDS))
                stem_shapes = tuple(stem_shape(stem) for stem in sorted(stems))
                exact_forms = set().union(*forms.values())
                for prefix in prefixes:
                    self.stems[category, prefix].append((entry, stem_shapes))
                    for form in exact_forms:
                        self.exact[form, category, prefix].add(entry)
                        self.exact[form, None, prefix].add(entry)
                        if prefix in senses:
                            self.exact_senses[form, category, prefix].add(entry)

        reviewed = reviewed if reviewed is not None else Path(__file__).with_name('reader-lexemes.json')
        for match in json.loads(reviewed.read_text(encoding='utf8')):
            for form in match['forms']:
                self.reviewed[normalize_form(form), gloss_words(match['gloss'])] = match['entries']

    def exact_entries(self, form, gloss, category, *, complete_sense=False):
        index = self.exact_senses if complete_sense else self.exact
        return index.get((normalize_form(form), category, gloss), ())

    def entries(self, form, lemma, gloss, category, witnesses=()):
        result = set(witnesses)
        if not gloss:
            return result
        source_forms = tuple(dict.fromkeys(normalize_form(item) for item in (form, lemma)))
        for source in source_forms:
            reviewed = {entry for entry in self.reviewed.get((source, gloss), ())
                        if entry in self.categories
                        and (category is None or self.categories[entry] == category)}
            if reviewed:
                return reviewed

        for source in source_forms:
            result.update(self.exact_entries(source, gloss, category))
        if category is not None:
            shapes = [stem_shape(source) for source in source_forms if source]
            for entry, targets in self.stems.get((category, gloss), ()):
                if any(similar_stems(shape, target) for shape in shapes for target in targets):
                    result.add(entry)
        return result
