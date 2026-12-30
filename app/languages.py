from __future__ import annotations

from typing import Final

SUPPORTED_LANGUAGES: Final = ("en", "fr", "de", "de-CH")
DEFAULT_LANGUAGE: Final = "en"

_LANGUAGE_NAMES: Final = {
    "en": "English",
    "fr": "French",
    "de": "German",
    "de-CH": "Swiss Standard German (Schweizer Hochdeutsch)",
}

_LANGUAGE_INSTRUCTIONS: Final = {
    "en": (
        "Write every human-readable generated value in English. Preserve source quotations, "
        "citations, identifiers, codes, URLs, dates, numbers, enum values, and French legal terms."
    ),
    "fr": (
        "Rédige toutes les valeurs générées lisibles en français. Conserve sans modification "
        "les citations source, identifiants, codes, URL, dates, nombres, valeurs d'énumération "
        "et termes juridiques français."
    ),
    "de": (
        "Schreibe alle menschenlesbaren generierten Werte auf Deutsch. Bewahre Quellenzitate, "
        "Belege, Identifikatoren, Codes, URLs, Datumsangaben, Zahlen, Enum-Werte und "
        "französische Rechtsbegriffe unverändert auf."
    ),
    "de-CH": (
        "Schreibe alle menschenlesbaren generierten Werte auf Schweizer Hochdeutsch "
        "(Schweizer Standarddeutsch, de-CH), nicht im Dialekt. Verwende Schweizer "
        "Rechtschreibung: ss statt ß und SS statt ẞ, etwa «Grüsse», «Schliessen» und "
        "«Massnahmen». Verwende passende Schweizer Versicherungsbegriffe, etwa "
        "«Selbstbehalt» und «Schadenfall». Formuliere sachlich und professionell. "
        "Die Ausgabesprache ändert weder die Rechtsordnung noch die Währung des Dossiers: "
        "wende nur die tatsächlich belegten Gesetze und Versicherungsbedingungen an; "
        "erfinde keine Schweizer Deckung und rechne keine Beträge um. Bewahre "
        "Quellenzitate, Belege, Personen- und Firmennamen, Adressen, Identifikatoren, "
        "Codes, URLs, Datumsangaben, Zahlen, Beträge, Währungen, JSON-Schlüssel, "
        "Enum-Werte und juristische Quellenverweise unverändert auf, auch wenn sie ß enthalten."
    ),
}


class UnsupportedLanguageError(ValueError):
    """Raised when an API caller requests an unsupported output language."""


def normalize_language(
    language: str | None,
    *,
    default: str = DEFAULT_LANGUAGE,
    strict: bool = False,
) -> str:
    normalized = (language or "").strip().lower()
    if not normalized:
        return default
    normalized = "de-CH" if normalized == "de-ch" else normalized.split("-", 1)[0]
    if normalized in SUPPORTED_LANGUAGES:
        return normalized
    if strict:
        raise UnsupportedLanguageError(
            f"Unsupported language '{language}'. Supported languages: "
            f"{', '.join(SUPPORTED_LANGUAGES)}."
        )
    return default


def require_language(language: str | None, *, default: str = DEFAULT_LANGUAGE) -> str:
    """Normalize an externally supplied locale and reject unsupported values."""
    return normalize_language(language, default=default, strict=True)


def base_language(language: str | None) -> str:
    """Language family for source matching, external search and static message catalogs."""
    return require_language(language).split("-", 1)[0]


def language_name(language: str | None) -> str:
    return _LANGUAGE_NAMES[normalize_language(language)]


def language_instruction(language: str | None) -> str:
    return _LANGUAGE_INSTRUCTIONS[normalize_language(language)]


_MESSAGES: Final = {
    "communication_signature": {
        "en": "Your adviser at {brand}",
        "fr": "Votre conseiller {brand}",
        "de": "Ihre Ansprechperson bei {brand}",
    },
    "communication_recipient": {
        "en": "Customer",
        "fr": "Client",
        "de": "Kunde",
    },
    "application_not_found": {
        "en": "Application not found.",
        "fr": "Dossier introuvable.",
        "de": "Antrag nicht gefunden.",
    },
    "analysis_started": {
        "en": "Analysis started.",
        "fr": "Analyse lancée.",
        "de": "Analyse gestartet.",
    },
    "processing_started": {
        "en": "Processing started in the background. Poll the application endpoint for status.",
        "fr": "Traitement lancé en arrière-plan. Interrogez le dossier pour connaître son statut.",
        "de": "Die Verarbeitung wurde im Hintergrund gestartet. Fragen Sie den Antrag für den Status ab.",
    },
    "analysis_in_progress": {
        "en": "An analysis is already in progress for this application.",
        "fr": "Une analyse est déjà en cours pour ce dossier.",
        "de": "Für diesen Antrag läuft bereits eine Analyse.",
    },
    "translation_failed": {
        "en": "The requested analysis translation could not be completed.",
        "fr": "La traduction demandée de l'analyse n'a pas pu être effectuée.",
        "de": "Die angeforderte Übersetzung der Analyse konnte nicht abgeschlossen werden.",
    },
    "webiq_not_configured": {
        "en": "Web intelligence is unavailable because Web IQ is not configured.",
        "fr": "La recherche web est indisponible car Web IQ n'est pas configuré.",
        "de": "Web-Intelligenz ist nicht verfügbar, da Web IQ nicht konfiguriert ist.",
    },
    "webiq_temporarily_unavailable": {
        "en": "Web intelligence is temporarily unavailable.",
        "fr": "La recherche web est momentanément indisponible.",
        "de": "Web-Intelligenz ist vorübergehend nicht verfügbar.",
    },
    "webiq_no_results": {
        "en": "No web results were found.",
        "fr": "Aucun résultat web n'a été trouvé.",
        "de": "Es wurden keine Webergebnisse gefunden.",
    },
    "webiq_missing_location": {
        "en": "Web verification was not performed: the claim has no municipality to search.",
        "fr": "Vérification web non effectuée : aucune commune du sinistre à rechercher.",
        "de": "Keine Webprüfung durchgeführt: Für den Schaden ist keine Gemeinde angegeben.",
    },
    "webiq_not_relevant": {
        "en": (
            "Web verification was not performed: the declaration names no weather event, fire "
            "or theft that public sources could confirm."
        ),
        "fr": (
            "Vérification web non effectuée : la déclaration ne mentionne ni événement "
            "climatique, ni incendie, ni vol que des sources publiques pourraient confirmer."
        ),
        "de": (
            "Keine Webprüfung durchgeführt: Die Meldung nennt kein Wetterereignis, keinen Brand "
            "und keinen Diebstahl, den öffentliche Quellen bestätigen könnten."
        ),
    },
    "fabric_not_configured": {
        "en": (
            "Portfolio data (claim volumes, amounts, statistics) is not connected in this "
            "environment. Ask about this case instead, or ask an administrator to connect the "
            "Microsoft Fabric data agent."
        ),
        "fr": (
            "Les données du portefeuille (volumes, montants, statistiques de sinistres) ne sont "
            "pas connectées dans cet environnement. Posez plutôt une question sur ce dossier, ou "
            "demandez à un administrateur de connecter l'agent de données Microsoft Fabric."
        ),
        "de": (
            "Portfoliodaten (Schadenvolumen, Beträge, Statistiken) sind in dieser Umgebung "
            "nicht angebunden. Stellen Sie stattdessen eine Frage zu diesem Fall oder bitten Sie "
            "einen Administrator, den Microsoft-Fabric-Datenagenten anzubinden."
        ),
    },
    "motor_date_match": {
        "en": "The dates given are consistent with the same incident.",
        "fr": "Les dates indiquées sont compatibles avec un même accident.",
        "de": "Die Datumsangaben passen zu demselben Unfall.",
    },
    "motor_date_question": {
        "en": "On which day did the collision occur, as distinct from the reporting date?",
        "fr": "Quel jour le choc a-t-il eu lieu, indépendamment de la date de déclaration ?",
        "de": "An welchem Tag ereignete sich der Unfall, unabhängig vom Meldedatum?",
    },
    "motor_time_match": {
        "en": "The reported times are consistent with the same collision.",
        "fr": "Les heures indiquées sont compatibles avec un même choc.",
        "de": "Die Zeitangaben passen zu demselben Zusammenstoß.",
    },
    "motor_time_question": {
        "en": "At what time did the vehicles first touch? Is this an estimate?",
        "fr": "À quelle heure les véhicules se sont-ils touchés ? Est-ce une estimation ?",
        "de": "Wann berührten sich die Fahrzeuge zuerst? Ist die Uhrzeit geschätzt?",
    },
    "motor_location_match": {
        "en": "Both accounts point to the same collision site.",
        "fr": "Les deux récits situent le choc au même endroit.",
        "de": "Beide Schilderungen deuten auf denselben Unfallort hin.",
    },
    "motor_location_question": {
        "en": "Where exactly did the vehicles first touch, before they were moved?",
        "fr": "Où précisément les véhicules se sont-ils touchés, avant tout déplacement ?",
        "de": "Wo genau berührten sich die Fahrzeuge zuerst, bevor sie umgestellt wurden?",
    },
    "motor_parties_match": {
        "en": "Each driver identifies the other driver or their vehicle.",
        "fr": "Chaque conducteur identifie l’autre ou son véhicule.",
        "de": "Beide Personen benennen die Gegenpartei oder deren Fahrzeug.",
    },
    "motor_parties_question": {
        "en": "Who filed each claim, and whom did each person identify as the other driver?",
        "fr": "Qui a déclaré chaque sinistre et qui chacun désigne-t-il comme tiers ?",
        "de": "Wer hat den jeweiligen Schaden gemeldet und wen als Gegenpartei angegeben?",
    },
    "motor_motion_question": {
        "en": "{vehicle}: at first contact, was the vehicle stationary or moving? If moving, in which direction?",
        "fr": "{vehicle} : au premier contact, le véhicule était-il à l’arrêt ou en mouvement ? S’il roulait, dans quel sens ?",
        "de": "{vehicle}: Stand das Fahrzeug beim ersten Kontakt oder bewegte es sich? Wenn es fuhr, in welche Richtung?",
    },
    "motor_motion_stopped": {
        "en": "{vehicle}: both accounts describe the vehicle as stationary at first contact.",
        "fr": "{vehicle} : les deux récits décrivent un véhicule à l’arrêt au premier contact.",
        "de": "{vehicle}: Laut beiden Schilderungen stand das Fahrzeug beim ersten Kontakt.",
    },
    "motor_motion_forward": {
        "en": "{vehicle}: both accounts describe forward motion at first contact.",
        "fr": "{vehicle} : d’après les deux récits, le véhicule avançait au premier contact.",
        "de": "{vehicle}: Laut beiden Schilderungen fuhr das Fahrzeug beim ersten Kontakt vorwärts.",
    },
    "motor_motion_reversing": {
        "en": "{vehicle}: both accounts describe the vehicle reversing at first contact.",
        "fr": "{vehicle} : d’après les deux récits, le véhicule reculait au premier contact.",
        "de": "{vehicle}: Laut beiden Schilderungen fuhr das Fahrzeug beim ersten Kontakt rückwärts.",
    },
    "motor_motion_moving": {
        "en": "{vehicle}: both accounts describe the vehicle as moving at first contact.",
        "fr": "{vehicle} : d’après les deux récits, le véhicule était en mouvement au premier contact.",
        "de": "{vehicle}: Laut beiden Schilderungen bewegte sich das Fahrzeug beim ersten Kontakt.",
    },
    "motor_contact_agreement": {
        "en": "First contact: {first} ({first_zone}) and {second} ({second_zone}).",
        "fr": "Premier contact : {first} ({first_zone}) et {second} ({second_zone}).",
        "de": "Erster Kontakt: {first} ({first_zone}) und {second} ({second_zone}).",
    },
    "motor_contact_compatible": {
        "en": "The reported areas are compatible, but the accounts differ in precision.",
        "fr": "Les zones indiquées sont compatibles, avec des degrés de précision différents.",
        "de": "Die genannten Kontaktstellen sind vereinbar, aber unterschiedlich genau beschrieben.",
    },
    "motor_contact_question": {
        "en": "Which areas touched first on each vehicle, as viewed from its own driver's seat?",
        "fr": "Quelles zones se sont touchées en premier, du point de vue du conducteur de chaque véhicule ?",
        "de": "Welche Stellen berührten sich zuerst, jeweils vom eigenen Fahrersitz aus gesehen?",
    },
    "motor_photo_after_move": {
        "en": "Both drivers describe photos taken after the vehicles were moved. These positions do not establish who was moving at first contact.",
        "fr": "Les deux conducteurs situent la prise de vue après le déplacement des véhicules. Ces positions ne permettent pas de savoir qui roulait au premier contact.",
        "de": "Beide Personen beschreiben Aufnahmen nach dem Umstellen der Fahrzeuge. Diese Positionen belegen nicht, wer beim ersten Kontakt in Bewegung war.",
    },
    "motor_photo_before_move": {
        "en": "Both drivers describe photos taken before the vehicles were moved. The positions alone do not establish motion at first contact.",
        "fr": "Les deux conducteurs situent la prise de vue avant le déplacement des véhicules. Les positions seules ne prouvent pas les mouvements au premier contact.",
        "de": "Beide Personen beschreiben Aufnahmen vor dem Umstellen der Fahrzeuge. Die Positionen allein belegen keine Bewegung beim ersten Kontakt.",
    },
    "motor_photo_question": {
        "en": "Which photo is each driver referring to, and had the vehicles already been moved?",
        "fr": "De quelle photo parle chaque conducteur et les véhicules avaient-ils déjà été déplacés ?",
        "de": "Auf welches Foto bezieht sich die jeweilige Person und waren die Fahrzeuge bereits umgestellt worden?",
    },
    "motor_component_bumper": {"en": "bumper", "fr": "pare-chocs", "de": "Stoßfänger"},
    "motor_component_light": {"en": "light", "fr": "feu", "de": "Leuchte"},
    "motor_component_indicator": {"en": "indicator", "fr": "clignotant", "de": "Blinker"},
    "motor_component_mirror": {"en": "mirror", "fr": "rétroviseur", "de": "Spiegel"},
    "motor_component_door": {"en": "door", "fr": "porte", "de": "Tür"},
    "motor_component_window": {"en": "window", "fr": "vitre", "de": "Scheibe"},
    "motor_component_windshield": {
        "en": "windshield",
        "fr": "pare-brise",
        "de": "Windschutzscheibe",
    },
    "motor_component_fender": {"en": "fender", "fr": "aile", "de": "Kotflügel"},
    "motor_component_hood": {"en": "hood", "fr": "capot", "de": "Motorhaube"},
    "motor_component_trunk": {"en": "trunk", "fr": "coffre", "de": "Kofferraum"},
    "motor_component_roof": {"en": "roof", "fr": "toit", "de": "Dach"},
    "motor_component_grille": {"en": "grille", "fr": "calandre", "de": "Kühlergrill"},
    "motor_component_wheel": {"en": "wheel", "fr": "roue", "de": "Rad"},
    "motor_component_tyre": {"en": "tyre", "fr": "pneu", "de": "Reifen"},
    "motor_component_sill": {"en": "sill", "fr": "bas de caisse", "de": "Schweller"},
    "motor_component_fairing": {"en": "fairing", "fr": "carénage", "de": "Verkleidung"},
    "motor_component_mudguard": {"en": "mudguard", "fr": "garde-boue", "de": "Schutzblech"},
    "motor_component_fork": {"en": "fork", "fr": "fourche", "de": "Gabel"},
    "motor_component_exhaust": {"en": "exhaust", "fr": "échappement", "de": "Auspuff"},
    "motor_component_handlebar": {"en": "handlebar", "fr": "guidon", "de": "Lenker"},
    "motor_component_lever": {"en": "lever", "fr": "levier", "de": "Hebel"},
    "motor_component_footrest": {"en": "footrest", "fr": "repose-pied", "de": "Fußraste"},
    "motor_component_fuel_tank": {"en": "fuel tank", "fr": "réservoir", "de": "Tank"},
    "motor_component_engine_cover": {
        "en": "engine cover",
        "fr": "carter moteur",
        "de": "Motordeckel",
    },
    "motor_component_pannier": {"en": "pannier", "fr": "valise latérale", "de": "Seitenkoffer"},
    "motor_component_frame": {"en": "frame", "fr": "cadre", "de": "Rahmen"},
    "motor_component_other": {"en": "other component", "fr": "autre pièce", "de": "anderes Teil"},
    "motor_part_not_checked": {
        "en": "{vehicle} · {part}: at least one driver did not check this part. What evidence shows its condition after the collision?",
        "fr": "{vehicle} · {part} : au moins un conducteur n’a pas vérifié cette pièce. Quel élément permet d’établir son état après le choc ?",
        "de": "{vehicle} · {part}: Mindestens eine Person hat dieses Teil nicht geprüft. Was belegt seinen Zustand nach dem Unfall?",
    },
    "motor_part_question": {
        "en": "{vehicle} · {part}: what condition was this part in immediately after the collision?",
        "fr": "{vehicle} · {part} : dans quel état était cette pièce juste après le choc ?",
        "de": "{vehicle} · {part}: In welchem Zustand war dieses Teil unmittelbar nach dem Unfall?",
    },
    "motor_part_damaged": {
        "en": "{vehicle} · {part}: both drivers report damage to this part.",
        "fr": "{vehicle} · {part} : les deux conducteurs signalent un dégât sur cette pièce.",
        "de": "{vehicle} · {part}: Beide Personen melden einen Schaden an diesem Teil.",
    },
    "motor_part_intact": {
        "en": "{vehicle} · {part}: both drivers describe this part as undamaged.",
        "fr": "{vehicle} · {part} : les deux conducteurs décrivent cette pièce comme intacte.",
        "de": "{vehicle} · {part}: Laut beiden Personen blieb dieses Teil unbeschädigt.",
    },
    "fraud_siu_suspect_images": {
        "en": "{count} suspicious image(s) — SIU review recommended.",
        "fr": "{count} image(s) suspecte(s) — contrôle SIU recommandé.",
        "de": "{count} verdächtige(s) Bild(er) — SIU-Prüfung empfohlen.",
    },
    "fraud_siu_suspect_images_declaration": {
        "en": "{count} suspicious image(s) and an inconsistent declaration — SIU review recommended.",
        "fr": "{count} image(s) suspecte(s) et déclaration incohérente — contrôle SIU recommandé.",
        "de": (
            "{count} verdächtige(s) Bild(er) und widersprüchliche Schadenmeldung — "
            "SIU-Prüfung empfohlen."
        ),
    },
    "fraud_siu_high_risk": {
        "en": "Risk score at or above the SIU threshold — SIU review recommended.",
        "fr": "Score de risque au seuil SIU ou au-delà — contrôle SIU recommandé.",
        "de": "Risikowert auf oder über der SIU-Schwelle — SIU-Prüfung empfohlen.",
    },
    "fraud_siu_high_risk_declaration": {
        "en": (
            "Risk score at or above the SIU threshold and an inconsistent declaration — "
            "SIU review recommended."
        ),
        "fr": (
            "Score de risque au seuil SIU ou au-delà et déclaration incohérente — "
            "contrôle SIU recommandé."
        ),
        "de": (
            "Risikowert auf oder über der SIU-Schwelle und widersprüchliche Schadenmeldung — "
            "SIU-Prüfung empfohlen."
        ),
    },
    "fraud_suspect_image_label": {
        "en": "Suspicious image: {filename}",
        "fr": "Image suspecte : {filename}",
        "de": "Verdächtiges Bild: {filename}",
    },
    "fraud_suspect_image_detail": {
        "en": "Authenticity score {score}% — manual review recommended.",
        "fr": "Score d'authenticité {score} % — vérification manuelle recommandée.",
        "de": "Echtheitswert {score} % — manuelle Prüfung empfohlen.",
    },
    "fraud_inconsistent_declaration_label": {
        "en": "Inconsistent declaration",
        "fr": "Déclaration incohérente",
        "de": "Widersprüchliche Schadenmeldung",
    },
    "fraud_inconsistent_declaration_detail": {
        "en": "Declaration/evidence consistency {score}% — discrepancies to investigate.",
        "fr": "Concordance déclaration/preuves {score} % — écarts à instruire.",
        "de": "Übereinstimmung Meldung/Belege {score} % — Abweichungen zu prüfen.",
    },
    "fraud_declaration_unscored": {
        "en": "Check the reported discrepancies against the evidence.",
        "fr": "Vérifier les écarts signalés à l’aide des pièces du dossier.",
        "de": "Gemeldete Abweichungen anhand der Belege prüfen.",
    },
    "fraud_image_content_filter": {
        "en": "Image rejected by the Azure content filter",
        "fr": "Image rejetée par le filtre de contenu Azure",
        "de": "Bild vom Azure-Inhaltsfilter abgelehnt",
    },
    "fraud_image_deployment_missing": {
        "en": "Vision deployment not found — check FRAUD_VISION_DEPLOYMENT",
        "fr": "Déploiement vision introuvable — vérifier FRAUD_VISION_DEPLOYMENT",
        "de": "Vision-Deployment nicht gefunden — FRAUD_VISION_DEPLOYMENT prüfen",
    },
    "fraud_image_rate_limited": {
        "en": "Rate limit reached — retry in a few moments",
        "fr": "Limite de débit atteinte — réessayer dans quelques instants",
        "de": "Ratenlimit erreicht — bitte gleich erneut versuchen",
    },
    "fraud_image_timeout": {
        "en": "The analysis timed out",
        "fr": "Délai d'attente dépassé pour l'analyse",
        "de": "Zeitüberschreitung bei der Analyse",
    },
    "fraud_image_auth_error": {
        "en": "Azure OpenAI authentication error",
        "fr": "Erreur d'authentification Azure OpenAI",
        "de": "Azure OpenAI-Authentifizierungsfehler",
    },
    "fraud_image_analysis_error": {
        "en": "Image analysis error",
        "fr": "Erreur d'analyse de l'image",
        "de": "Fehler bei der Bildanalyse",
    },
    "fraud_image_unstructured": {
        "en": "Analysis error — unstructured result",
        "fr": "Erreur d'analyse — résultat non structuré",
        "de": "Analysefehler — unstrukturiertes Ergebnis",
    },
    "fraud_image_unavailable": {
        "en": "The file could not be loaded",
        "fr": "Impossible de charger le fichier",
        "de": "Die Datei konnte nicht geladen werden",
    },
    "fraud_no_photos": {
        "en": "Fraud check not run: the claim has no photos to analyse.",
        "fr": "Contrôle fraude non effectué : le dossier ne contient aucune photo à analyser.",
        "de": "Keine Betrugsprüfung durchgeführt: Der Schadenfall enthält keine Fotos.",
    },
}


def localized_message(key: str, language: str | None) -> str:
    """Return generated API status/error text in the requested language."""
    locale = normalize_language(language)
    messages = _MESSAGES.get(key)
    if messages is None:
        raise KeyError(key)
    message = messages[locale.split("-", 1)[0]]
    return message.replace("ß", "ss").replace("ẞ", "SS") if locale == "de-CH" else message
