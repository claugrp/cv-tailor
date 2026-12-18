"""Utilidades de texto para el validador: normalización, cifras y términos.

Todo aquí es determinista y sin modelo de lenguaje. Esa es la gracia: lo que
vigila al LLM no puede ser otro LLM, porque heredaría sus mismos fallos.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# --------------------------------------------------------------------------
# Normalización y tokens
# --------------------------------------------------------------------------


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def norm(text: str) -> str:
    """Minúsculas y sin tildes: 'Análisis' y 'analisis' pasan a ser iguales."""
    return strip_accents(text).lower()


# Un token es una secuencia de letras/dígitos que puede llevar separadores
# internos: scikit-learn, Node.js, CI/CD, Master's, C++, C#.
TOKEN_RE = re.compile(r"[^\W_]+(?:[-'’./][^\W_]+)*[+#]*", re.UNICODE)
_PART_SPLIT_RE = re.compile(r"[-'’./]")
_SENTENCE_END = set(".!?\n•")


@dataclass(frozen=True)
class Token:
    text: str
    sentence_initial: bool

    def parts(self) -> list[str]:
        return [p for p in _PART_SPLIT_RE.split(self.text) if p]


def tokenize(text: str) -> list[Token]:
    tokens: list[Token] = []
    for match in TOKEN_RE.finditer(text):
        idx = match.start() - 1
        while idx >= 0 and text[idx] in " \t\"'“”«»(¿¡-–—":
            idx -= 1
        initial = idx < 0 or text[idx] in _SENTENCE_END
        tokens.append(Token(match.group(0), initial))
    return tokens


def token_parts_set(text: str) -> set[str]:
    """Conjunto normalizado de tokens completos y de sus partes."""
    result: set[str] = set()
    for token in tokenize(text):
        result.add(norm(token.text))
        for part in token.parts():
            result.add(norm(part))
    return result


def word_count(text: str) -> int:
    return len(TOKEN_RE.findall(text))


# --------------------------------------------------------------------------
# Cifras
# --------------------------------------------------------------------------

_NUMBER_RE = re.compile(r"\d[\d.,]*\d|\d")

_NUMBER_WORDS = {
    "dos": "2", "tres": "3", "cuatro": "4", "cinco": "5", "seis": "6",
    "siete": "7", "ocho": "8", "nueve": "9", "diez": "10", "once": "11",
    "doce": "12", "quince": "15", "veinte": "20", "cien": "100", "mil": "1000",
    "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
    "seven": "7", "eight": "8", "nine": "9", "ten": "10", "eleven": "11",
    "twelve": "12", "fifteen": "15", "twenty": "20", "hundred": "100",
    "thousand": "1000",
}
# "once" (11 en español) también es "una vez" en inglés, y "mil" forma parte de
# expresiones corrientes: solo cuentan como cifra en el idioma que corresponde.
_AMBIGUOUS_NUMBER_WORDS = {"once": "es", "mil": "es"}


def number_signatures(text: str, lang: str | None = None) -> set[str]:
    """Firmas de todas las cifras del texto, independientes del formato.

    Se eliminan los separadores, de modo que "0,89" y "0.89" dan "089", y
    "10.400" y "10,400" dan "10400". Así una traducción correcta no dispara
    falsas alarmas, pero cambiar 0,89 por 0,98 sí se detecta. Los numerales
    escritos con letra ("cinco años") se convierten a dígitos.
    """
    signatures = {re.sub(r"[.,]", "", m.group(0)) for m in _NUMBER_RE.finditer(text)}
    for token in tokenize(text):
        word = norm(token.text)
        value = _NUMBER_WORDS.get(word)
        if value is None:
            continue
        only_in = _AMBIGUOUS_NUMBER_WORDS.get(word)
        if only_in and lang and lang != only_in:
            continue
        signatures.add(value)
    return signatures


# --------------------------------------------------------------------------
# Fechas
# --------------------------------------------------------------------------

MONTH_NAMES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
    "septiembre", "setiembre", "octubre", "noviembre", "diciembre",
    "january", "february", "april", "june", "july", "august", "september",
    "october", "november", "december",
]  # se excluyen "march" y "may": son palabras corrientes en inglés.


def month_names_in(text: str) -> set[str]:
    words = {norm(t.text) for t in tokenize(text)}
    return {m for m in MONTH_NAMES if m in words}


# --------------------------------------------------------------------------
# Términos protegidos
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Term:
    """Un término protegido con todas sus formas de aparecer en un texto."""

    canonical: str
    insensitive: tuple[re.Pattern[str], ...]
    sensitive: tuple[re.Pattern[str], ...]
    forms: tuple[str, ...] = ()

    def found_in(self, text_norm: str, text_cased: str) -> bool:
        return any(p.search(text_norm) for p in self.insensitive) or any(
            p.search(text_cased) for p in self.sensitive
        )


def _boundary_pattern(form: str, flags: int = 0) -> re.Pattern[str]:
    # Límites de palabra propios: \b falla con términos como "C++" o ".NET".
    return re.compile(r"(?<![0-9A-Za-z])" + re.escape(form) + r"(?![0-9A-Za-z+#])", flags)


def make_term(canonical: str, aliases: list[str], case_sensitive: set[str]) -> Term:
    """Compila un término. Las formas ambiguas (las de `case_sensitive` y las de
    una sola letra) solo coinciden con sus mayúsculas exactas: así "Go" no salta
    con el verbo inglés "go", ni "IA" con cualquier palabra."""
    insensitive: list[re.Pattern[str]] = []
    sensitive: list[re.Pattern[str]] = []
    forms = tuple(f.strip() for f in dict.fromkeys([canonical, *aliases]) if f.strip())
    for form in forms:
        cased = strip_accents(form)
        if form in case_sensitive or len(cased) <= 1:
            sensitive.append(_boundary_pattern(cased))
        else:
            insensitive.append(_boundary_pattern(cased.lower()))
    return Term(canonical, tuple(insensitive), tuple(sensitive), forms)


def find_term_objects(text: str, terms: list[Term]) -> list[Term]:
    cased = strip_accents(text)
    lowered = cased.lower()
    return [t for t in terms if t.found_in(lowered, cased)]


def find_terms(text: str, terms: list[Term]) -> set[str]:
    """Nombres canónicos de los términos protegidos presentes en `text`."""
    return {t.canonical for t in find_term_objects(text, terms)}


def contains_phrase(text: str, phrase: str) -> bool:
    return bool(_boundary_pattern(norm(phrase)).search(norm(text)))


# --------------------------------------------------------------------------
# Deriva léxica e idioma
# --------------------------------------------------------------------------

_STOP_ES = set(
    "a al algo ante antes como con contra cual cuando de del desde donde durante "
    "e el ella ellas ellos en entre era es esa ese eso esta este esto estos "
    "fue ha han hasta hay la las le les lo los mas me mi mis muy no nos o os "
    "otra otro para pero por que se sea ser si sin sobre son su sus tambien "
    "te tiene todo tu un una uno unos y ya mediante asi cada sus".split()
)
_STOP_EN = set(
    "a about all also an and any are as at be been both but by can each for "
    "from had has have he her his i if in into is it its more my no not of on "
    "or our she so such than that the their them then there these they this "
    "those through to under up was we were what when which while who will "
    "with would you your using used".split()
)
STOPWORDS = _STOP_ES | _STOP_EN


def content_stems(text: str) -> list[str]:
    """Raíces aproximadas (5 primeras letras) de las palabras con contenido."""
    stems = []
    for token in tokenize(text):
        for part in token.parts():
            word = norm(part)
            if len(word) >= 4 and word.isalpha() and word not in STOPWORDS:
                stems.append(word[:5])
    return stems


def detect_language(text: str) -> str:
    """Distingue español de inglés contando palabras vacías. Sin dependencias."""
    words = [norm(t.text) for t in tokenize(text)]
    es_only = _STOP_ES - _STOP_EN
    en_only = _STOP_EN - _STOP_ES
    es = sum(1 for w in words if w in es_only)
    en = sum(1 for w in words if w in en_only)
    return "en" if en > es else "es"
