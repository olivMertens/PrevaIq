"""External evidence that fits a claim: Aurora weather, Web IQ searches and their place.

Weather and public sources prove a weather event (hail, storm, flood) or a local fact
(fire, theft), not an ordinary road collision. Property claims always get them; an
automotive claim gets them only when its declaration names such an event.
"""

from __future__ import annotations

import re
from typing import Any

from .jurisdiction import application_jurisdiction

AUTOMOTIVE_PERSONA = "automotive_claims"

# Declared nature first, then the description: the words the claimant used.
_DECLARATION_KEYS = (
    "NatureSinistre",
    "CauseOfLoss",
    "TypeSinistre",
    "CirconstancesSinistre",
    "Circonstances",
    "DescriptionSinistre",
)

_WEATHER_EVENT_RE = re.compile(
    r"gr[êe]l\w*|temp[êe]te|ouragan|cyclone|tornade|vents? violents?|rafales?|orages?|foudre"
    r"|inondation|inond[ée]e?s?|submersion|crue|intemp[ée]ries?|neige|verglas|gel\b|givre"
    r"|pluies?|averses?|brouillard|grand froid|canicule|catastrophe naturelle|cat-?nat"
    r"|hagel\w*|sturm|unwetter|gewitter|überschwemm\w*|hochwasser|blitz\w*|glatteis|schnee"
    r"|hail\w*|storm|flood\w*|lightning|snow|black ice|heavy rain|hurricane",
    re.I,
)
# Local facts public news can confirm, beyond the weather.
_LOCAL_EVENT_RE = re.compile(
    r"incendi\w*|\bfeu\b|vol\b|vol[ée]e?\b|cambriol\w*|vandalis\w*|[ée]meutes?|attentat"
    r"|brand\b|diebstahl|gestohlen|vandal\w*|fire\b|theft|stolen|riot",
    re.I,
)
# "pas de pluie", "aucune grêle", "sans verglas", "keine Hagel": a denied event.
_NEGATION_RE = re.compile(
    r"\b(?:pas|aucune?|sans|ni|no|not|without|kein\w*|ohne|nicht)\b"
    r"(?:[^\w.!?;]+\w+){0,2}[^\w.!?;]*$",
    re.I,
)


def extracted_value(app_md: Any, keys: list[str] | tuple[str, ...], default: str = "") -> str:
    """First non-empty extracted field among ``keys``, plain or prefixed (CU / LLM).

    Mirrors the frontend getFieldValue() logic.
    """
    fields = getattr(app_md, "extracted_fields", None) or {}
    for key in keys:
        for prefix in ("", "llm_extracted:", "cu_extracted:"):
            entry = fields.get(f"{prefix}{key}")
            if isinstance(entry, dict):
                value = entry.get("value")
                if value is not None and str(value).strip():
                    return str(value).strip()
            elif isinstance(entry, str) and entry.strip():
                return entry.strip()
    return default


# Municipality after a French postcode, up to a separator ("33000 Bordeaux - cave" -> "Bordeaux").
_POSTCODE_CITY_RE = re.compile(
    r"\b\d{5}\s+([A-Za-zÀ-ÖØ-öø-ÿ'’][A-Za-zÀ-ÖØ-öø-ÿ'’\- ]*?)(?=\s*(?:[,;()—–\d]|\s-\s|$))"
)
# Swiss postcode ("8400 Winterthur", "CH-9000 St. Gallen"), never the end of a date or amount.
_SWISS_POSTCODE_CITY_RE = re.compile(
    r"(?:\bCH-\s?|(?<![\d'’.,]))\b\d{4}\s+"
    r"([A-Za-zÀ-ÖØ-öø-ÿ'’][A-Za-zÀ-ÖØ-öø-ÿ'’.\-/ ]*?)(?=\s*(?:[,;()—–\d]|\s-\s|$))"
)
_SWISS_CANTON_SUFFIX_RE = re.compile(
    r"\s+(?:AG|AI|AR|BE|BL|BS|FR|GE|GL|GR|JU|LU|NE|NW|OW|SG|SH|SO|SZ|TG|TI|UR|VD|VS|ZG|ZH)$"
)
# A place written without postcode ends with the town: "Carrefour rue Renan, Issy-les-Moulineaux".
_TOWN_WORD_RE = re.compile(r"^[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’.\-]*$")
_TOWN_PARTICLES = frozenset(
    {"de", "du", "des", "la", "le", "les", "lès", "sur", "sous", "en", "et", "am", "an", "im"}
)
_STREET_WORDS = frozenset(
    {
        "rue", "avenue", "av", "boulevard", "bd", "chemin", "route", "rte", "place", "allée",
        "allee", "impasse", "quai", "cours", "carrefour", "rond-point", "parking", "autoroute",
        "nationale", "départementale", "sortie", "pont", "zone", "centre", "strasse", "gasse",
        "weg", "platz",
    }
)  # fmt: skip


def _town_without_postcode(lieu: str) -> str:
    """Last comma-separated part of ``lieu`` when it reads as a town name, else ""."""
    if "," not in (lieu or ""):
        return ""
    part = lieu.rsplit(",", 1)[1].strip(" .;-—–")
    words = part.split()
    if not part or len(part) > 60 or not 1 <= len(words) <= 5 or re.search(r"\d", part):
        return ""
    if words[0].lower().strip(".") in _STREET_WORDS:
        return ""
    if not _TOWN_WORD_RE.match(words[0]):
        return ""
    if any(not _TOWN_WORD_RE.match(word) and word.lower() not in _TOWN_PARTICLES for word in words):
        return ""
    return part


def search_place(lieu: str, adresse: str = "", ville: str = "", country: str = "FR") -> str:
    """Municipality used in public-source searches; never the street address (personal data).

    ``country`` selects the postcode format: 5 digits in France, 4 digits in Switzerland.
    """
    swiss = country == "CH"
    pattern = _SWISS_POSTCODE_CITY_RE if swiss else _POSTCODE_CITY_RE
    for value in (lieu, adresse, ville):
        match = pattern.search(value or "")
        if match:
            city = re.sub(r"\bcedex\b.*$", "", match.group(1), flags=re.I).strip(" -'’")
            if swiss:
                city = _SWISS_CANTON_SUFFIX_RE.sub("", city.rstrip(" ./")).strip()
            if city:
                return city
    ville = (ville or "").strip()
    if ville and not re.search(r"\d", ville) and len(ville) <= 60:
        return ville
    return _town_without_postcode(lieu)


def claim_search_place(app_md: Any) -> str:
    """Municipality of the claim from the extracted fields (see ``search_place``)."""
    return search_place(
        extracted_value(app_md, ["LieuSinistre"]),
        extracted_value(app_md, ["AdresseAssure", "Adresse"]),
        extracted_value(app_md, ["Ville", "Commune", "CommuneSinistre"]),
        country=application_jurisdiction(app_md).country,
    )


def _declaration_text(app_md: Any) -> str:
    return " ".join(value for key in _DECLARATION_KEYS if (value := extracted_value(app_md, [key])))


def _mentions(pattern: re.Pattern[str], text: str) -> bool:
    """True when ``text`` names one of the events, not only to deny it."""
    return any(not _NEGATION_RE.search(text[: match.start()]) for match in pattern.finditer(text))


def is_automotive(app_md: Any) -> bool:
    return (getattr(app_md, "persona", "") or "") == AUTOMOTIVE_PERSONA


def weather_relevant(app_md: Any) -> bool:
    """Aurora weather evidence fits the claim: always for property, weather events for auto."""
    return not is_automotive(app_md) or _mentions(_WEATHER_EVENT_RE, _declaration_text(app_md))


def web_check_relevant(app_md: Any) -> bool:
    """Web IQ fits the claim: always for property; weather or local events (fire, theft) for auto."""
    if not is_automotive(app_md):
        return True
    text = _declaration_text(app_md)
    return _mentions(_WEATHER_EVENT_RE, text) or _mentions(_LOCAL_EVENT_RE, text)


def external_checks(app_md: Any) -> dict[str, Any]:
    """What the UI offers: Aurora, Web IQ, and the municipality Web IQ would search."""
    return {
        "aurora": weather_relevant(app_md),
        "web": web_check_relevant(app_md),
        "place": claim_search_place(app_md),
    }
