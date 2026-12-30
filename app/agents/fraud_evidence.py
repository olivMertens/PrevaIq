"""Fraud evidence for the claim workflows.

The Complet and Fraude workflows no longer ask an agent to call the fraud tool. They read
the fraud analysis the fraud panel shows while it still describes the claim (same files
and extracted content, every photo covered) and otherwise run the fraud pipeline once,
storing the result exactly like the "Run fraud analysis" button. The evidence is rendered
as localized Markdown for the case handler, with the review marker the workflows read.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ..config import Settings
from ..languages import base_language, localized_message, normalize_language, require_language
from ..storage import ApplicationMetadata, fraud_source_revision
from ..utils import setup_logging
from .tools import _reconcile_fraud_assessment, claim_image_files

logger = setup_logging()

STORED = "stored"
PIPELINE = "pipeline"
_MAX_ITEMS = 5


@dataclass(frozen=True)
class FraudEvidence:
    source: str  # STORED or PIPELINE
    analysis: dict[str, Any]


def current_fraud_analysis(app_md: ApplicationMetadata) -> dict[str, Any] | None:
    """The stored fraud analysis while it still describes the claim, else None."""
    analysis = app_md.fraud_analysis
    if not isinstance(analysis, dict) or not isinstance(analysis.get("overall_assessment"), dict):
        return None
    analysed = {
        image.get("filename")
        for image in analysis.get("image_analyses") or []
        if isinstance(image, dict)
    }
    if not set(claim_image_files(app_md)) <= analysed:
        return None  # one photo was analysed on its own, or photos were added since
    revision = analysis.get("source_revision")
    if revision:
        return analysis if revision == fraud_source_revision(app_md) else None
    # Results stored before source revisions: current unless the files were extracted since.
    stages = (app_md.orchestration or {}).get("stages") or {}
    extracted_at = (stages.get("extraction") or {}).get("completed_at")
    stamp = analysis.get("analysis_timestamp") or ""
    return analysis if not extracted_at or stamp >= extracted_at else None


def stored_fraud_evidence(
    settings: Settings,
    app_md: ApplicationMetadata,
    analysis: dict[str, Any],
    language: str,
) -> FraudEvidence:
    """The stored analysis in the requested language, healed like the fraud panel shows it."""
    from ..processing import analysis_source_locale, translate_analysis_payload

    locale = require_language(language)
    analysis = copy.deepcopy(analysis)
    source = normalize_language(analysis.get("language"), default=analysis_source_locale(app_md))
    if base_language(source) != base_language(locale):
        try:
            analysis = translate_analysis_payload(
                settings,
                {"fraud_analysis": analysis},
                source_language=source,
                target_language=locale,
            )["fraud_analysis"]
        except Exception:  # noqa: BLE001 - the facts stay usable in the source language
            logger.warning(
                "Stored fraud analysis of %s kept in %s: translation failed",
                app_md.id,
                source,
                exc_info=True,
            )
    return FraudEvidence(STORED, _reconcile_fraud_assessment(analysis, locale))


def run_fraud_evidence(settings: Settings, app_id: str, language: str) -> FraudEvidence:
    """Run the fraud pipeline once and store its result on the claim (blocking)."""
    from ..claims.api import run_and_save_fraud_analysis

    response = run_and_save_fraud_analysis(settings, app_id, language=require_language(language))
    return FraudEvidence(PIPELINE, response.model_dump())


_LABELS: dict[str, dict[str, Any]] = {
    "en": {
        "risk": "Fraud risk",
        "level": {"LOW": "low", "MODERATE": "moderate", "HIGH": "high"},
        "siu": "SIU referral recommended",
        "no_siu": "no SIU referral",
        STORED: "Source: fraud analysis stored on {date}; the claim files have not changed since.",
        PIPELINE: "Source: fraud pipeline run now; the result is stored on the claim.",
        "attention": "Points of attention",
        "indicators": "Fraud indicators",
        "declaration": "Declaration and photos",
        "consistent": "consistent",
        "inconsistent": "inconsistent",
        "unresolved": "not enough information to compare",
        "clarify": "Questions for the policyholder",
        "declared": "declared",
        "observed": "observed",
        "photos": "Photos",
        "authentic": "no manipulation detected",
        "suspect": "to check",
        "web": "Web check",
        "severity": {
            "high": "high",
            "medium": "medium",
            "low": "low",
            "critical": "critical",
            "moderate": "moderate",
            "minor": "minor",
        },
    },
    "fr": {
        "risk": "Risque de fraude",
        "level": {"LOW": "faible", "MODERATE": "modéré", "HIGH": "élevé"},
        "siu": "transmission au SIU recommandée",
        "no_siu": "pas de transmission au SIU",
        STORED: (
            "Source : analyse fraude enregistrée le {date} ; les pièces du dossier n'ont pas "
            "changé depuis."
        ),
        PIPELINE: "Source : pipeline fraude exécuté maintenant ; le résultat est enregistré.",
        "attention": "Points d'attention",
        "indicators": "Indicateurs de fraude",
        "declaration": "Déclaration et photos",
        "consistent": "cohérentes",
        "inconsistent": "incohérentes",
        "unresolved": "comparaison non concluante",
        "clarify": "Questions à poser à l’assuré",
        "declared": "déclaré",
        "observed": "observé",
        "photos": "Photos",
        "authentic": "aucune retouche détectée",
        "suspect": "à vérifier",
        "web": "Vérification web",
        "severity": {
            "high": "élevée",
            "medium": "moyenne",
            "low": "faible",
            "critical": "critique",
            "moderate": "modérée",
            "minor": "mineure",
        },
    },
    "de": {
        "risk": "Betrugsrisiko",
        "level": {"LOW": "niedrig", "MODERATE": "mittel", "HIGH": "hoch"},
        "siu": "Weitergabe an die SIU empfohlen",
        "no_siu": "keine Weitergabe an die SIU",
        STORED: (
            "Quelle: am {date} gespeicherte Betrugsanalyse; die Unterlagen des Schadenfalls "
            "sind seither unverändert."
        ),
        PIPELINE: "Quelle: Betrugsanalyse soeben ausgeführt; das Ergebnis ist gespeichert.",
        "attention": "Hinweise",
        "indicators": "Betrugsindikatoren",
        "declaration": "Schadenmeldung und Fotos",
        "consistent": "stimmig",
        "inconsistent": "widersprüchlich",
        "unresolved": "kein eindeutiger Abgleich möglich",
        "clarify": "Rückfragen an die versicherte Person",
        "declared": "gemeldet",
        "observed": "beobachtet",
        "photos": "Fotos",
        "authentic": "keine Bearbeitung erkannt",
        "suspect": "zu prüfen",
        "web": "Webprüfung",
        "severity": {
            "high": "hoch",
            "medium": "mittel",
            "low": "niedrig",
            "critical": "kritisch",
            "moderate": "mittel",
            "minor": "gering",
        },
    },
}
_DATE_FORMATS = {"en": "%Y-%m-%d %H:%M UTC", "fr": "%d/%m/%Y %H:%M UTC", "de": "%d.%m.%Y %H:%M UTC"}


def _percent(value: Any, locale: str) -> str:
    try:
        number = round(float(value) * 100)
    except (TypeError, ValueError):
        number = 0
    return f"{number}%" if locale == "en" else f"{number} %"


def _date(stamp: str, locale: str) -> str:
    try:
        return datetime.fromisoformat(stamp).strftime(_DATE_FORMATS[locale])
    except (TypeError, ValueError):
        return stamp or "?"


def _section(title: str, lines: list[str]) -> list[str]:
    return ["", f"**{title}**", *lines[:_MAX_ITEMS]] if lines else []


def needs_review(analysis: dict[str, Any]) -> bool:
    """A material ambiguity needs a human answer, not necessarily a fraud referral."""
    overall = analysis.get("overall_assessment") or {}
    declaration = analysis.get("declaration_verification") or {}
    return (
        str(overall.get("overall_fraud_risk", "LOW")).upper() != "LOW"
        or bool(overall.get("siu_referral_recommended"))
        or bool(declaration.get("clarification_questions"))
        or any(
            isinstance(image, dict) and image.get("error")
            for image in analysis.get("image_analyses") or []
        )
    )


def render_fraud_evidence(evidence: FraudEvidence, language: str) -> str:
    """Localized Markdown of the fraud evidence: verdict first, then its reasons."""
    locale = base_language(language)
    labels = _LABELS[locale]
    colon = " : " if locale == "fr" else ": "
    analysis = evidence.analysis
    overall = analysis.get("overall_assessment") or {}
    band = str(overall.get("overall_fraud_risk", "LOW")).upper()
    siu = labels["siu"] if overall.get("siu_referral_recommended") else labels["no_siu"]
    if overall.get("siu_referral_recommended") and overall.get("siu_referral_reason"):
        siu += f"{colon}{overall['siu_referral_reason']}"
    lines = [
        f"**{labels['risk']}{colon}{labels['level'].get(band, band)} "
        f"({_percent(overall.get('risk_score'), locale)})** — {siu}"
    ]
    if overall.get("summary"):
        lines += ["", str(overall["summary"]).strip()]
    source = labels[evidence.source].format(
        date=_date(analysis.get("analysis_timestamp", ""), locale)
    )
    lines += ["", f"_{source}_"]

    severity = labels["severity"]
    lines += _section(
        labels["attention"],
        [
            f"- **{item['label']}** ({severity.get(item.get('priority'), item.get('priority'))})"
            + (f" — {item['detail']}" if item.get("detail") else "")
            for item in overall.get("attention_items") or []
            if isinstance(item, dict) and item.get("label")
        ],
    )
    lines += _section(
        labels["indicators"],
        [
            f"- {severity.get(item.get('severity'), item.get('severity'))} — {item['description']}"
            for item in overall.get("fraud_indicators") or []
            if isinstance(item, dict) and item.get("description")
        ],
    )
    declaration = analysis.get("declaration_verification")
    if isinstance(declaration, dict):
        consistent = declaration.get("overall_consistent")
        verdict = labels["unresolved"]
        if consistent is not None:
            verdict = labels["consistent" if consistent else "inconsistent"]
            if declaration.get("consistency_score") is not None:
                verdict += f" ({_percent(declaration['consistency_score'], locale)})"
        details = [f"- {verdict}"]
        observations = declaration.get("visual_observations")
        if isinstance(observations, dict):
            cause = observations.get("cause_indicators")
            if isinstance(cause, str) and cause.strip():
                details.append(f"- {cause.strip()}")
        for item in declaration.get("discrepancies") or []:
            if isinstance(item, dict):
                text = item.get("explanation") or (
                    f"{labels['declared']}{colon}{item.get('declared', '')} / "
                    f"{labels['observed']}{colon}{item.get('observed', '')}"
                )
                details.append(f"- {text}")
        lines += _section(labels["declaration"], details)
        lines += _section(
            labels["clarify"], [f"- {q}" for q in declaration.get("clarification_questions") or []]
        )
    lines += _section(
        labels["photos"],
        [
            f"- `{image.get('filename', '?')}` — "
            + (
                str(image["error"])
                if image.get("error")
                else f"{labels['authentic' if image.get('is_likely_authentic') else 'suspect']} "
                f"({_percent(image.get('authenticity_score'), locale)})"
            )
            for image in analysis.get("image_analyses") or []
            if isinstance(image, dict)
        ],
    )
    web = analysis.get("web_intelligence")
    if isinstance(web, dict):
        skipped = web.get("skipped")
        text = (
            localized_message(f"webiq_{skipped}", language)
            if skipped in ("not_relevant", "missing_location")
            else web.get("overall_assessment")
        )
        if text:
            lines += _section(labels["web"], [f"- {text}"])
    if needs_review(analysis):
        lines += ["", "`requires_human_review: true`"]
    return "\n".join(lines)
