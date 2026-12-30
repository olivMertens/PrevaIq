"""Verify the auto and underwriting upload sets without calling AI services."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import fitz
import pytest

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "assets" / "demo-prevaiq"
AUTO = DEMO / "automotive-claims" / "parking-impact"
UNDERWRITING = DEMO / "health-underwriting"
AUTO_FILES = {
    "thread2-01-client-accident-auto.pdf",
    "thread2-02-prevaiq-reponse-auto.pdf",
    "crash_portière_enfoncée.png",
}


def _text(path: Path) -> str:
    with fitz.open(path) as document:
        assert not document.is_encrypted
        assert document.embfile_count() == 0
        return "\n".join(page.get_text() for page in document)


def test_auto_upload_set_is_exact_and_readable() -> None:
    assert {path.name for path in AUTO.iterdir() if path.is_file()} == AUTO_FILES
    initial = _text(AUTO / "thread2-01-client-accident-auto.pdf")
    reply = _text(AUTO / "thread2-02-prevaiq-reponse-auto.pdf")
    assert "29 janvier 2026" in initial
    assert "crash_portière_enfoncée.png" in initial
    assert "SIN-2026-AUTO-00142" in reply
    assert "Service Sinistres Auto" in reply
    assert "Service Sinistres Habitation" not in reply
    assert "non incluses dans cette demo" in reply
    photo = fitz.Pixmap(AUTO / "crash_portière_enfoncée.png")
    assert min(photo.width, photo.height) >= 768


def test_shared_scenes_keep_original_photos_and_change_only_one_account() -> None:
    from app.provenance import detect_provenance
    from scripts.generate_motor_photo_cases import DIRECTORY, SCENES

    manifest = json.loads((DIRECTORY / "manifest.json").read_text("utf-8"))
    entries = {item["id"]: item for item in manifest["scenes"]}
    assert set(entries) == {"niort", "chauray", "la-rochelle", "nantes"}
    assert len({entry["photoSha256"] for entry in entries.values()}) == len(entries)
    for scene in SCENES:
        entry = entries[scene.slug]
        folder = DIRECTORY / scene.slug
        photo = folder / "scene.png"
        variants = ["a", "b", "c"] if scene.slug == "niort" else ["a", "b"]
        assert entry["messageVariants"] == variants
        assert {p.name for p in folder.iterdir()} == {
            "scene.png",
            "declaration-a.pdf",
            "declaration-b.pdf",
            *(f"message-{variant}.pdf" for variant in variants),
            *(["message-208.pdf"] if scene.slug == "niort" else []),
        }
        assert hashlib.sha256(photo.read_bytes()).hexdigest() == entry["photoSha256"]
        assert detect_provenance(photo.read_bytes(), photo.name)["ai_generated"] is True
        assert min(fitz.Pixmap(photo).width, fitz.Pixmap(photo).height) >= 1024
        assert entry["consistent"] == scene.consistent in ("a", "b")
        forms = dict(zip(("a", "b"), scene.statements, strict=True))
        for prefix, intro, statements in (
            ("declaration", scene.circumstances, forms),
            ("message", scene.message_intro, scene.messages),
        ):
            common = set()
            for variant, statement in statements.items():
                path = folder / f"{prefix}-{variant}.pdf"
                with fitz.open(path) as document:
                    assert len(document) == 1 and not document[0].get_images()
                text = " ".join(_text(path).split())
                assert len(text) < 4000 and "Document fictif" in text
                for value in (
                    scene.reference,
                    scene.policy,
                    scene.owner,
                    scene.plate,
                    scene.vehicle,
                    scene.third_party,
                    entry["city"],
                    entry["postcode"],
                    scene.date,
                    scene.time,
                    intro,
                    statement,
                ):
                    assert value in text, (path, value)
                if prefix == "message":
                    assert entry["messagePreview"] in text and "MESSAGE DE L’ASSURÉ" in text
                assert not any(word in text.lower() for word in ("fraude", "corrigé", "variante"))
                common.add(text.replace(statement, ""))
            assert len(common) == 1 and len(set(statements.values())) == len(statements)


def test_niort_pair_is_two_drivers_not_two_versions_of_the_same_claim():
    from scripts.generate_motor_photo_cases import DIRECTORY

    pair = json.loads((DIRECTORY / "manifest.json").read_text("utf-8"))["comparison"]
    clio, peugeot = pair["claims"]
    assert pair["photo"] == "niort/scene.png"
    assert clio["pdf"] == "niort/message-a.pdf"
    assert clio["owner"] != peugeot["owner"] and clio["reference"] != peugeot["reference"]
    texts = []
    for driver, other in ((clio, peugeot), (peugeot, clio)):
        path = DIRECTORY / driver["pdf"]
        with fitz.open(path) as pdf:
            assert len(pdf) == 1
        text = " ".join(_text(path).split())
        assert text.index(driver["owner"]) < text.index(other["owner"])
        assert driver["reference"] in text and other["reference"] not in text
        assert driver["vehicle"] in text and driver["excerpt"] in text
        assert "79000 Niort 23/04/2026" in text and "Avenue de Paris" in text
        texts.append(text)
    left, right = texts
    assert "AUTO-PRV-7928146" in left and "AUTO-PRV-7916532" in right
    assert "15 h 20" in left and "il etait arreté" in left
    assert "15 h 22 environ" in right and "ma 208 avançait encore" in right
    assert "Mon PC AVG a frotté son coin ARD" in right
    assert "feu ARD cassé" in left and "Pour le feu de la Clio j’ai pas regardé" in right


def test_informal_accounts_keep_corrections_doubts_and_observable_differences():
    def message(city, letter):
        path = ROOT / "frontend" / "public" / "demo" / "motor" / city / f"message-{letter}.pdf"
        return " ".join(_text(path).split())

    assert "j’ai mis ARG... dsl je rectifie c ARD, pas gauche" in message("niort", "a")
    assert "j’ai mis ARD... dsl je rectifie c ARG, pas droite" in message("niort", "b")
    unclear = message("niort", "c")
    assert "PC a drte" in unclear and "du sien ou du mien" in unclear and "revérifier" in unclear
    assert "bleu foncé" in message("chauray", "a") and "rouge foncé" in message("chauray", "b")
    assert "tout le coté G est intact" in message("la-rochelle", "a")
    bike = message("la-rochelle", "b")
    assert bike.index("carter G") < bike.index("coté D du 2RM") < bike.index("équili bre")
    assert "tole blanche est enfoncée" in bike
    assert "portiere AVG enfoncée" in message("nantes", "a")
    assert "Les 2 portes a gauche sont intactes" in message("nantes", "b")


def test_first_contact_sketches_match_the_photographed_sides_without_overlap() -> None:
    from scripts.generate_motor_photo_cases import DIRECTORY, SCENES

    for scene in SCENES:
        path = DIRECTORY / "corrections" / f"{scene.slug}.svg"
        assert path.read_text("utf-8") == scene.sketch()
        with fitz.open(path) as svg, fitz.open("pdf", svg.convert_to_pdf()) as pdf:
            drawings = pdf[0].get_drawings()
        # The two silhouettes are the largest filled shapes; the dot marks first contact.
        silhouettes = sorted(
            (item["rect"] for item in drawings if item["fill"]),
            key=lambda rect: rect.get_area(),
            reverse=True,
        )[:2]
        contact = drawings[-1]["rect"]
        assert (silhouettes[0] & silhouettes[1]).get_area() < 0.1, scene.slug
        assert all(body.intersects(contact) for body in silhouettes), scene.slug
        insured, other = scene.insured, scene.other
        x, y = insured.contact
        tx, ty = other.contact
        if scene.slug == "niort":
            assert insured.motion == "reverse" and other.motion == "stopped"
            assert insured.heading == other.heading and x > 0 > tx and y > 0 > ty
        elif scene.slug == "chauray":
            assert x > 0 and y > 0 and tx > 0 > ty and -180 < other.heading < -90
        elif scene.slug == "la-rochelle":
            assert insured.heading == other.heading and other.motion == "stopped"
            assert x > 0 > tx  # The left engine cover touches the ground, not the van.
        else:
            assert x < 0 and y < 0 and tx < 0 and ty < 0 and 90 < other.heading < 180


def test_underwriting_upload_contains_questionnaire_and_labs() -> None:
    path = UNDERWRITING / "souscription-sante-lefevre.pdf"
    assert {item.name for item in UNDERWRITING.iterdir() if item.is_file()} == {path.name}
    with fitz.open(path) as document:
        assert len(document) == 3
        assert "LEFEVRE Antoine" in document[0].get_text()
        assert "QUESTIONNAIRE DE SANTE" in document[1].get_text()
        labs = document[2].get_text()
        assert "HbA1c" in labs
        assert "5,4" in labs
        assert "mmol/L" in labs
    text = _text(path)
    assert "Amlodipine" in text
    assert "178 cm / 86 kg" in text
    assert "01/05/2026" in text


@pytest.mark.parametrize("locale", ["en", "fr", "de"])
def test_guide_upload_names_resolve_exactly(locale: str) -> None:
    content = json.loads((ROOT / "frontend" / "messages" / f"{locale}.json").read_text("utf-8"))
    scenarios = content["demoGuide"]["scenarios"]
    for filename in AUTO_FILES:
        assert filename in scenarios["auto"]["steps"][1]["detail"]
        assert (AUTO / filename).is_file()
    assert "souscription-sante-lefevre.pdf" in scenarios["sante"]["steps"][1]["detail"]
    assert len(scenarios["auto"]["steps"]) == len(scenarios["sante"]["steps"]) == 6


def test_underwriting_generator_uses_the_canonical_folder(tmp_path: Path) -> None:
    from scripts.generate_demo_underwriting import generate_underwriting_pdf, get_brand

    generate_underwriting_pdf(replace(get_brand("prevaiq"), demo_output_dir=str(tmp_path)))
    output = tmp_path / "health-underwriting" / "souscription-sante-lefevre.pdf"
    assert output.is_file()
    assert not (tmp_path / "sante").exists()
    assert "Amlodipine" in _text(output)
