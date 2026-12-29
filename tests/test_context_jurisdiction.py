"""Context labels and tasks follow the claim's jurisdiction (France vs Switzerland)."""

from __future__ import annotations

from types import SimpleNamespace

from app.processing import generate_context_labels, generate_context_tasks

_SWISS_FIELDS = {
    "llm_extracted:NatureSinistre": {"value": "Hagel / Sturm (Elementarschaden)"},
    "llm_extracted:DescriptionSinistre": {
        "value": "Hagelzug, zerbrochenes Schaufenster, Wassereintritt im Atelier"
    },
    "cu_extracted:AdresseAssure": {"value": "Kakaogasse 7, 8400 Winterthur"},
    "llm_extracted:MontantEstime": {"value": "CHF 1'697'400.00"},
}
_FRENCH_FIELDS = {
    "llm_extracted:NatureSinistre": {"value": "Tempête"},
    "cu_extracted:AdresseAssure": {"value": "42 rue des Vignobles, 33000 Bordeaux"},
    "llm_extracted:MontantEstime": {"value": "6,560.00 EUR"},
}
_VERIFIED_EVENT = {
    "overall_assessment": {"risk_score": 0.1, "overall_fraud_risk": "low"},
    "web_intelligence": {
        "event_verified": True,
        "findings": [{"summary": "Hagelzug bestätigt"}],
        "source_urls": ["https://example.test/news"],
    },
}


def _profile(*perils, **flags):
    """The claim profile the nano classifier stores (app/claim_profile.py)."""
    return {"perils": list(perils), "weather_related": False, **flags}


_SWISS_PROFILE = _profile("hail", "storm", "glass_breakage", weather_related=True)
_FRENCH_PROFILE = _profile("storm", weather_related=True)


def _claim(fields, files=(), fraud=None, profile=None):
    return SimpleNamespace(
        persona="habitation_claims",
        claim_profile=profile,
        extracted_fields=fields,
        llm_outputs={},
        fraud_analysis=fraud,
        files=[SimpleNamespace(filename=name) for name in files],
        status="completed",
        sentiment_analysis=None,
    )


def test_auto_collision_does_not_use_property_rules_and_surfaces_initial_flags():
    case = _claim(
        {
            "NatureSinistre": {"value": "Collision / dégâts avec tiers"},
            "TiersImplique": {"value": "oui"},
        },
        profile=_profile("collision", "third_party_liability"),
    )
    case.persona = "automotive_claims"
    case.llm_outputs = {
        "fraud_detection": {
            "red_flag_analysis": {
                "parsed": {
                    "red_flags": [{"indicator": "Déclaration manquante"}],
                }
            }
        }
    }
    labels = {item["key"]: item for item in generate_context_labels(case)}
    assert "sinistre_auto" in labels and "rc_habitation" not in labels
    assert labels["indicateurs_fraude"]["tooltip"] == "Déclaration manquante"
    assert "siu_referral" not in labels
    tasks = {item["key"]: item["task"] for item in generate_context_tasks(case)}
    assert tasks["verify_coverage"].endswith("CG Auto")
    assert tasks["third_party_recourse"] == "Engager recours tiers"


def test_health_claim_does_not_request_vehicle_repairs_or_damage_photos():
    case = _claim({"Description": {"value": "tiers payant"}})
    case.persona = "life_health_claims"
    assert generate_context_labels(case)[0]["key"] == "sinistre_sante"
    text = " ".join(item["task"] for item in generate_context_tasks(case))
    assert "CG Santé" in text and "réparation" not in text and "Photos" not in text


def test_legacy_auto_suggestions_refresh_context_without_writing_to_storage(monkeypatch, tmp_path):
    import asyncio
    import api_server
    from app import openai_client, storage

    original = {
        "id": "legacy",
        "status": "completed",
        "persona": "automotive_claims",
        "context_tasks": [{"task": "Vérifier couverture CG Habitation"}],
        "context_labels": [{"key": "rc_habitation", "label": "RC Habitation"}],
    }
    monkeypatch.setattr(storage, "_resolve_application_metadata", lambda *_: ("legacy", original))
    settings = SimpleNamespace(
        app=SimpleNamespace(storage_root=str(tmp_path)), openai=object(), brand_name="PrevaIQ"
    )
    monkeypatch.setattr(api_server, "load_settings", lambda: settings)

    def respond(_, messages, **kwargs):
        assert "never home insurance or IRSI" in messages[0]["content"]
        assert "CG Auto" in messages[1]["content"]
        assert "Habitation" not in messages[1]["content"]
        return {"content": '{"suggestions":["CG Auto ?"]}'}

    monkeypatch.setattr(openai_client, "chat_completion", respond)
    result = asyncio.run(api_server.generate_chat_suggestions("legacy", {"language": "fr"}))
    assert result["suggestions"] == ["CG Auto ?"]
    assert original["context_labels"][0]["key"] == "rc_habitation"
    assert not list(tmp_path.iterdir())


def test_automotive_affiliation_needs_a_unique_insured_not_a_driver(monkeypatch, tmp_path):
    import api_server
    from app import customer360, storage

    case = storage.ApplicationMetadata(
        "collision", "2026-01-01", None, "completed", [], "automotive_claims"
    )
    case.extracted_fields = {"Conducteur": {"value": "Paul Martin"}}
    customers = [
        {"id": "driver", "name": "Paul Martin"},
        {"id": "insured", "name": "Camille Durand"},
    ]
    monkeypatch.setattr(customer360, "list_customers", lambda *_: customers)
    monkeypatch.setattr(customer360, "load_customer_journey", lambda *_: [])
    monkeypatch.setattr(customer360, "save_customer_journey", lambda *_: None)
    monkeypatch.setattr(api_server, "save_application_metadata", lambda *_: None)
    api_server._try_auto_affiliate_customer(case, str(tmp_path))
    assert not case.external_reference
    case.extracted_fields["cu:InsuredName"] = {"value": "DURAND Camille"}
    customers.append({"id": "duplicate", "name": "Camille Durand"})
    api_server._try_auto_affiliate_customer(case, str(tmp_path))
    assert not case.external_reference
    customers.pop()
    api_server._try_auto_affiliate_customer(case, str(tmp_path))
    assert case.external_reference == "insured"


def test_swiss_labels_use_chf_and_the_elementar_regime():
    labels = {
        label["key"]: label
        for label in generate_context_labels(
            _claim(_SWISS_FIELDS, fraud=_VERIFIED_EVENT, profile=_SWISS_PROFILE)
        )
    }

    assert {"garantie_tempete", "bris_glace", "regime_elementar", "sinistre_majeur"} <= set(labels)
    assert "CHF" in labels["sinistre_majeur"]["tooltip"]
    assert "€" not in labels["sinistre_majeur"]["tooltip"]
    assert labels["evenement_confirme"]["source_url"] == "https://example.test/news"
    assert not {"regime_catnat", "convention_irsi", "catnat_confirmee"} & set(labels)


def test_swiss_tasks_follow_the_avb_and_chf():
    tasks = {
        task["key"]: task
        for task in generate_context_tasks(
            _claim(
                _SWISS_FIELDS,
                files=["schadenmeldung-geschaeftsversicherung.pdf", "IMG_20260828_104112.jpg"],
                profile=_SWISS_PROFILE,
            )
        )
    }

    assert tasks["verify_tempete_coverage"]["task"].endswith("AVB (CH)")
    assert "CHF" in tasks["mandate_expert"]["task"]
    assert "€" not in tasks["mandate_expert"]["task"]
    missing = tasks["collect_missing_docs"]["task"]
    assert (
        "Devis ou facture" in missing and "Déclaration" not in missing and "Photos" not in missing
    )
    assert "verify_catnat" not in tasks


def test_french_claims_keep_euro_and_cat_nat():
    labels = {
        label["key"]: label
        for label in generate_context_labels(
            _claim(_FRENCH_FIELDS, fraud=_VERIFIED_EVENT, profile=_FRENCH_PROFILE)
        )
    }
    tasks = {
        task["key"]: task
        for task in generate_context_tasks(_claim(_FRENCH_FIELDS, profile=_FRENCH_PROFILE))
    }

    assert "€" in labels["sinistre_majeur"]["tooltip"]
    assert "catnat_confirmee" in labels and "evenement_confirme" not in labels
    assert tasks["verify_tempete_coverage"]["task"] == "Vérifier couverture tempête — CG Habitation"
    assert "€" in tasks["mandate_expert"]["task"]


def _label_keys(profile) -> set[str]:
    fields = {"llm_extracted:NatureSinistre": {"value": "Grêle / tempête"}}
    return {label["key"] for label in generate_context_labels(_claim(fields, profile=profile))}


def test_guarantee_labels_come_from_the_claim_profile_not_the_wording():
    assert "rc_habitation" not in _label_keys(_profile("hail", "storm"))
    assert "rc_habitation" in _label_keys(_profile("hail", "third_party_liability"))
    # Without a profile the wording is not parsed: only the generic guarantee is shown.
    assert _label_keys(None) & {"garantie_tempete", "rc_habitation"} == set()
    assert "sinistre_habitation" in _label_keys(None)
