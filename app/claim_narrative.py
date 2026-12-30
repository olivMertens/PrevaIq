"""Shared reading rules and original written evidence for claim analysis."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .file_capabilities import detect_media_type

READING_RULES = (
    "Lis le récit dans sa langue, même en style SMS, avec fautes, mots collés ou coupés, "
    "sigles et fragments dans le désordre. Interprète une abréviation seulement en contexte. "
    "Distingue chaque auteur, les faits affirmés, les négations, les questions et les hypothèses. "
    "Une rectification explicite du même auteur remplace le seul fait corrigé. Reconstitue "
    "l'ordre des événements par les repères temporels, pas l'ordre des phrases. Ne complète "
    "pas un passage omis. Ne corrige jamais de toi-même un nom, un identifiant, une date, "
    "un montant ou un côté. La qualité de rédaction n'indique ni fraude ni responsabilité."
)
MOTOR_READING_RULES = (
    READING_RULES + " Distingue l'assuré et le tiers. En contexte de carrosserie, "
    "« feu ARD » peut désigner le feu arrière droit, « PC AVG » le pare-chocs avant "
    "côté gauche. VL et 2RM peuvent désigner un véhicule léger et un deux-roues motorisé, "
    "pas nécessairement ceux de l'assuré. AR ou PC isolés sont ambigus. "
    "« Pas à G, je voulais dire à D » "
    "ne décrit pas deux impacts. Si le véhicule, la pièce ou le côté reste ambigu, "
    "ne le devine pas à partir de la photo ou du devis."
)


def is_visual_page(page: dict) -> bool:
    return page.get("image_analysis") is not None or detect_media_type(
        str(page.get("file", ""))
    ) in ("image", "video")


def written_page_text(pages: Iterable[dict]) -> str:
    """Keep written pages in upload order, never compare a photo with its own caption."""
    return "\n\n".join(
        page["markdown"]
        for page in pages
        if isinstance(page, dict)
        and isinstance(page.get("markdown"), str)
        and page["markdown"].strip()
        and not is_visual_page(page)
    )


def declaration_source_text(app_md: Any) -> str:
    """Older claims can have combined Markdown only, including photo-only claims."""
    pages = getattr(app_md, "markdown_pages", None)
    if pages:
        return written_page_text(pages)
    files = getattr(app_md, "files", None)
    if files and all(detect_media_type(f.filename) in ("image", "video") for f in files):
        return ""
    return getattr(app_md, "document_markdown", None) or ""


def declaration_excerpt(text: str, limit: int = 4000) -> str:
    """Reserve a third of the bounded context for late corrections and follow-ups."""
    if len(text) <= limit:
        return text
    gap = "\n\n[… passage omis …]\n\n"
    if limit <= len(gap):
        raise ValueError("Declaration excerpt must leave room for the omission marker")
    tail_length = (limit - len(gap)) // 3
    head_end = limit - len(gap) - tail_length
    tail_start = len(text) - tail_length
    # Avoid turning a clipped identifier or side abbreviation into a different one.
    while head_end and not text[head_end].isspace() and not text[head_end - 1].isspace():
        head_end -= 1
    while (
        tail_start < len(text)
        and not text[tail_start - 1].isspace()
        and not text[tail_start].isspace()
    ):
        tail_start += 1
    return text[:head_end].rstrip() + gap + text[tail_start:].lstrip()
