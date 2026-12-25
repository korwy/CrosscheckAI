"""Lightweight, offline topic normalization for candidate retrieval.

The vocabulary maps common property expressions across domains and languages.
Unknown words remain available as entity anchors.
"""

import re
import unicodedata

# Multiword expressions are applied before individual tokens.
PHRASES = {
    "memorized secret": "password",
    "memorised secret": "password",
    "memorized secrets": "password",
    "memorised secrets": "password",
    "due date": "deadline",
    "time limit": "timeout",
    "response time": "response timeout",
    "publication date": "document date",
    "single factor": "",
    "durée de conservation": "retention period",
    "storage duration": "retention",
    "storage period": "retention",
    "de contraseña": "password",
    "longitud mínima": "minimum length",
    "longitud máxima": "maximum length",
    "plazo máximo": "maximum timeout",
    "maximale länge": "maximum length",
    "minimale länge": "minimum length",
}
GROUPS = {
    "password": "passwords contraseña contraseñas passwort passwörter",
    "record": "records dossier dossiers",
    "retention": "retained retention conservation",
    "period": "duration durée",
    "minimum": "min mínima mínimo minimale",
    "maximum": "max máxima máximo maximale",
    "length": "longitud länge",
    "age": "edad alter",
    "applicant": "applicants",
    "annual": "yearly",
    "vacation": "leave",
    "entitlement": "allowance",
    "frequency": "interval cadence",
    "timeout": "timeouts",
    "file": "upload uploads files",
    "size": "sizes",
    "document": "publication",
    "permission": "prohibition permissions permitted prohibited authorization",
    "deadline": "due",
    "response": "respuesta",
    "encryption": "encrypted encrypting",
}
# Common Turkish property terms support local cross-language matching.
TURKISH = {
    "şifre": "password",
    "parola": "password",
    "minimum": "minimum",
    "maksimum": "maximum",
    "uzunluk": "length",
    "uzunluğu": "length",
    "yaş": "age",
    "yaşı": "age",
    "süre": "period",
    "süresi": "period",
    "saklama": "retention",
    "kayıt": "record",
    "kayıtları": "record",
    "ücret": "fee",
    "ücreti": "fee",
    "maliyet": "cost",
    "maliyeti": "cost",
    "erişim": "access",
    "erişimi": "access",
    "izin": "permission",
    "hesap": "account",
    "hesabı": "account",
    "veri": "data",
    "ödeme": "payment",
    "tarih": "date",
    "tarihi": "date",
    "şifreler": "password",
    "başvuru": "applicant",
}
PHRASES.update({"en az": "minimum", "en fazla": "maximum"})
WORDS = {word: root for root, variants in GROUPS.items() for word in variants.split()}
WORDS.update(TURKISH)
STOP = {"the", "of", "for", "a", "an", "and", "in", "to", "status", "limit", "limits"}
BOUNDS = {"minimum", "maximum"}
PROPERTIES = {
    "length",
    "age",
    "retention",
    "timeout",
    "size",
    "frequency",
    "permission",
    "encryption",
    "entitlement",
    "deadline",
    "date",
    "title",
    "identifier",
    "availability",
    "version",
    "subject",
    "logging",
}


def canonical_word(word: str) -> str:
    if word in WORDS:
        return WORDS[word]
    for suffix in ("lar", "ler"):
        if word.endswith(suffix) and word[: -len(suffix)] in TURKISH:
            return TURKISH[word[: -len(suffix)]]
    return word


def tokens(topic: str) -> frozenset[str]:
    value = unicodedata.normalize("NFC", topic.casefold()).replace("i\u0307", "i")
    value = " ".join(re.findall(r"\w+", value))
    for phrase, replacement in PHRASES.items():
        value = re.sub(r"\b" + re.escape(phrase) + r"\b", replacement, value)
    result = {canonical_word(word) for word in value.split() if word not in STOP}
    if "retention" in result:
        result.discard("period")
    return frozenset(result)


def similar(a: frozenset[str], b: frozenset[str]) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    if (a & BOUNDS) != (b & BOUNDS):
        return False
    pa, pb = a & PROPERTIES, b & PROPERTIES
    # A property qualifier can refine a property, but distinct properties
    # should not match just because they share an entity.
    if pa and pb and not pa & pb:
        return False
    if ("date" in pa) != ("date" in pb):
        return False
    shared = a & b
    if not shared:
        return False
    # Require a shared property or multiple informative words. A lone generic
    # entity is insufficient to send a pair to the comparison stage.
    if not (shared & PROPERTIES) and len(shared) < 2:
        return False
    threshold = 0.65 if a - b and b - a else 0.5
    return len(shared) / len(a | b) >= threshold
