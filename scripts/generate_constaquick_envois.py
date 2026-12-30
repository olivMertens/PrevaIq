"""Generate the simulated Constaquick sends shown in the motor-claims inbox.

Constaquick (the mobile accident-report demo) sends a declaration with ``POST /api/envoi``: the
server returns a reference, a simulated insurer acknowledgement and the PDF of the joint accident
report. This script runs a local Constaquick checkout and lets that code produce each send:

* its browser modules build the case file (form, rules reading of the account, sketch, photos);
* its page exports the sketch shown in box 13 and posts the declaration;
* its ``/api/envoi`` route writes the PDF and the acknowledgement.

Each send runs at a fixed simulated time (server and browser), so the reference, the
acknowledgement and the PDF carry the dates of the accident. Nothing calls Azure: the account is
read by Constaquick's rules, corrected where those rules misread it, and the e-mail copy stays
simulated. All people, vehicles, contracts and addresses are fictitious.

Requires Node 24+, a Constaquick checkout with its ``node_modules`` and Playwright for Python::

    python scripts/generate_constaquick_envois.py --constaquick ../constaquick
    python scripts/generate_constaquick_envois.py --constaquick ../constaquick --only camille-durand-issy
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "frontend" / "public" / "demo" / "constaquick"
NIORT_PHOTO = ROOT / "frontend" / "public" / "demo" / "motor" / "niort" / "scene.png"
INSURER = "PrevaIQ Assurances"
PHOTO_ROUTE = "/__prevaiq__/photos/"

# Server clock: Date is shifted so that "now" is the simulated send time.
CLOCK = """
const cible = Date.parse(process.env.PREVAIQ_HORLOGE);
if (Number.isFinite(cible)) {
  const decalage = cible - Date.now();
  const Reelle = Date;
  globalThis.Date = class extends Reelle {
    constructor(...a) { if (a.length === 0) super(Reelle.now() + decalage); else super(...a); }
    static now() { return Reelle.now() + decalage; }
  };
}
"""

BROWSER_CLOCK = """
(() => {
  const decalage = Date.parse(%s) - Date.now();
  const Reelle = Date;
  globalThis.Date = class extends Reelle {
    constructor(...a) { if (a.length === 0) super(Reelle.now() + decalage); else super(...a); }
    static now() { return Reelle.now() + decalage; }
  };
})();
"""

# Builds the case file with Constaquick's own modules and stores it where its page reads it.
BUILD = r"""
async (s) => {
  const etat = await import('/src/etat.ts');
  const { constatVide } = await import('/src/shared/constat.ts');
  const { appliquerExtraction } = await import('/src/shared/analyse.ts');
  const { analyserRecit } = await import('/src/shared/heuristique.ts');
  const { recomposerScene, sceneVierge } = await import('/src/shared/croquis.ts');
  const demo = await import('/src/shared/demo.ts');
  const { preparerPhoto } = await import('/src/preparation.ts');
  const { CLES_STOCKAGE } = await import('/src/shared/marque.ts');
  const { tFr } = await import('/src/shared/i18n.ts');

  const fusion = (cible, source) => {
    for (const [k, v] of Object.entries(source || {})) {
      if (v && typeof v === 'object' && !Array.isArray(v) && cible[k] && typeof cible[k] === 'object') fusion(cible[k], v);
      else cible[k] = v;
    }
    return cible;
  };

  let d;
  if (s.demo) {
    d = await etat.scenarioDemo(s.demo);
  } else {
    d = etat.dossierVide();
    d.constat = constatVide(2, new Date(s.accident));
    d.constat.lieu = { pays: 'France', ...s.lieu.constat };
    d.lieu = { ...s.lieu.carte, meteo: null, source: 'BAN', precisionM: 8, origine: 'carte' };
  }
  const recit = s.recit ?? d.recit;
  const constat = structuredClone(d.constat);
  fusion(constat, s.constat);
  s.vehicules.forEach((v, i) => fusion(constat.vehicules[i], v));

  const lecture = analyserRecit(recit, { nbVehicules: constat.vehicules.length });
  (s.lecture?.vehicules || []).forEach((v, i) => fusion(lecture.vehicules[i], v));
  if (s.lecture?.croquis) fusion(lecture.croquis, s.lecture.croquis);
  const profil = s.profil ? fusion(structuredClone(demo.PROFIL_DEMO), s.profil) : null;
  const r = appliquerExtraction(constat, lecture, { profil, rues: d.lieu?.rues || [], moi: 'A' });
  const ancienne = s.demo ? d.scene : sceneVierge(r.semantique.modele);
  const scene = recomposerScene(r.semantique, ancienne, r.constat.vehicules);

  const photos = [...(s.demo ? d.photos : [])];
  for (const p of s.photos || []) {
    const prep = await preparerPhoto(await (await fetch(p.url)).blob());
    const id = etat.nouvelIdPhoto();
    photos.push({
      id, dataUrl: prep.dataUrl, legende: p.legende, vue: p.vue, mesures: prep.mesures, par: 'A',
      meta: demo.metaDemo(r.constat, p.meta),
      annotations: p.annotations.map((a, i) => ({ ...a, id: `a-${i + 1}` })),
      versions: [{ ...etat.versionPreparee(id, prep, 'galerie'), n: 1, par: 'A' }],
    });
  }

  d = etat.completerImpacts({
    ...d, etape: 3, nbIndemnes: s.nbIndemnes, constat: r.constat, semantique: r.semantique, scene, photos,
    recit, recitB: '',
    analyse: { source: 'regles', extraction: lecture, empreinteRecits: etat.empreinteRecits({ recit, recitB: '' }), avertissements: r.avertissements, le: new Date().toISOString() },
  });
  await new Promise((ok) => setTimeout(ok, 800));
  localStorage.setItem(CLES_STOCKAGE.dossier, JSON.stringify({ ...d, rendu: null, utiliserRendu: false }));
  return {
    ecarts: etat.ecartsDossier(d, tFr),
    avertissements: r.avertissements,
    impacts: r.constat.vehicules.map((v) => [v.id, v.pointDeChoc, v.circonstances]),
    photos: d.photos.length,
    fichiers: s.demo ? demo.scenarioDemoParId(s.demo).photos.map((p) => p.fichier) : [],
  };
}
"""


@dataclass
class Send:
    slug: str
    sent_at: str  # simulated send time (Europe/Paris offset)
    arrival: str  # "inbox": already received; "live": arrives during the demo
    declarant: dict[str, str]
    other_party: dict[str, str]
    accident: dict[str, str]
    scenario: dict[str, Any]


def _niort_place() -> dict[str, Any]:
    return {
        "constat": {
            "adresse": "48 avenue de Paris (sortie de stationnement)",
            "commune": "Niort",
            "codePostal": "79000",
            "lat": 46.324677,
            "lon": -0.455325,
        },
        "carte": {
            "lat": 46.324677,
            "lon": -0.455325,
            "label": "48 Avenue de Paris 79000 Niort",
            "rues": ["Avenue de Paris"],
        },
    }


MAELLE = {
    "type": "voiture",
    "assure": {
        "nom": "Verdier",
        "prenom": "Maëlle",
        "adresse": "5 impasse de l’Exemple",
        "codePostal": "79000",
        "contact": "06 00 00 00 01",
    },
    "vehicule": {
        "marque": "Renault",
        "modele": "Clio",
        "immatriculation": "GE-274-VP",
        "couleur": "bleue",
    },
    "assurance": {
        "societe": INSURER,
        "contrat": "AUTO-PRV-7928146",
        "carteVerte": "PRV-7928146",
        "validiteDu": "2026-01-01",
        "validiteAu": "2026-12-31",
        "agence": "Agence Niort Centre (fictive)",
        "degatsAssures": True,
    },
    "conducteur": {
        "dateNaissance": "1994-09-02",
        "permis": "140879300211",
        "categorie": "B",
        "permisValideJusquau": "2034-09-01",
        "memeQueAssure": True,
    },
}

LUC = {
    "type": "voiture",
    "assure": {
        "nom": "Gautier",
        "prenom": "Luc",
        "adresse": "18 rue de l’Exemple, Chauray",
        "codePostal": "79180",
        "contact": "06 00 00 00 02",
    },
    "vehicule": {
        "marque": "Peugeot",
        "modele": "208",
        "immatriculation": "FV-352-JH",
        "couleur": "grise",
    },
    "assurance": {
        "societe": INSURER,
        "contrat": "AUTO-PRV-7916532",
        "carteVerte": "PRV-7916532",
        "validiteDu": "2025-09-15",
        "validiteAu": "2026-09-14",
        "agence": "Agence Niort Centre (fictive)",
        "degatsAssures": True,
    },
    "conducteur": {
        "dateNaissance": "1979-02-17",
        "permis": "990479100582",
        "categorie": "B",
        "permisValideJusquau": "2033-02-16",
        "memeQueAssure": True,
    },
}


def _known_by_other(profile: dict[str, Any]) -> dict[str, Any]:
    """What a driver copies from the other one on the spot: name, car, insurer, no contract."""
    return {
        "type": "voiture",
        "assure": {k: profile["assure"][k] for k in ("nom", "prenom")},
        "vehicule": dict(profile["vehicule"]),
        "assurance": {"societe": profile["assurance"]["societe"]},
        "conducteur": {"memeQueAssure": True},
    }


def _niort_photo(captions: list[dict[str, Any]], legend: str, minutes: int) -> list[dict]:
    return [
        {
            "url": PHOTO_ROUTE + "niort-scene.png",
            "legende": legend,
            "vue": "ensemble",
            "meta": {"nordM": 6, "estM": -9, "minutes": minutes},
            "annotations": captions,
        }
    ]


SENDS = (
    Send(
        slug="camille-durand-issy",
        sent_at="2026-12-15T09:44:00+01:00",
        arrival="inbox",
        declarant={
            "name": "Camille Durand",
            "vehicle": "Renault Clio bleue",
            "plate": "EX-456-PL",
            "contract": "HZ-2026-004512",
        },
        other_party={
            "name": "Paul Martin",
            "vehicle": "Peugeot 208 grise",
            "plate": "GH-482-KL",
            "insurer": "Vigie Assurances (fictif)",
        },
        accident={"date": "2026-12-15", "time": "09:32", "place": "Issy-les-Moulineaux (92130)"},
        scenario={
            "demo": "carrefour",
            "recit": None,  # Constaquick's own demo account
            "nbIndemnes": 2,
            "profil": {"assurance": {"societe": INSURER}},
            "constat": {
                "blesses": False,
                "degatsAutresVehicules": False,
                "degatsObjets": False,
                "temoins": "M. Lefèvre, 3 rue Danton, 92130 Issy-les-Moulineaux, 06 11 22 33 44",
            },
            "vehicules": [
                {},
                {
                    "assure": {
                        "nom": "MARTIN",
                        "prenom": "Paul",
                        "adresse": "8 avenue Victor Hugo",
                        "codePostal": "92170",
                    },
                    "vehicule": {
                        "marque": "Peugeot",
                        "modele": "208",
                        "immatriculation": "GH-482-KL",
                        "couleur": "grise",
                    },
                    "assurance": {
                        "societe": "Vigie Assurances (fictif)",
                        "contrat": "VG-7781-2045",
                        "validiteDu": "2026-06-01",
                        "validiteAu": "2027-05-31",
                    },
                },
            ],
        },
    ),
    Send(
        slug="maelle-verdier-niort",
        sent_at="2026-04-23T16:12:00+02:00",
        arrival="inbox",
        declarant={
            "name": "Maëlle Verdier",
            "vehicle": "Renault Clio bleue",
            "plate": "GE-274-VP",
            "contract": "AUTO-PRV-7928146",
        },
        other_party={
            "name": "Luc Gautier",
            "vehicle": "Peugeot 208 grise",
            "plate": "FV-352-JH",
            "insurer": INSURER,
        },
        accident={"date": "2026-04-23", "time": "15:20", "place": "Niort (79000)"},
        scenario={
            "accident": "2026-04-23T15:20:00+02:00",
            "lieu": _niort_place(),
            "nbIndemnes": 2,
            "recit": (
                "bjr, la 208 en face sur la photo c apres. on a dégagé la rue et il a fait demi "
                "tour pr se garer. au moment du choc il etait arreté derriere moi dans le meme "
                "sens. je reculais tt doucement de ma place, les parechocs ont touché. pour ma "
                "clio j’ai mis ARG... dsl je rectifie c ARD, pas gauche. PC rayé et déformé + feu "
                "ARD cassé. la 208 était un peu sur ma droite, son coin AVG est frotté."
            ),
            "constat": {
                "blesses": False,
                "degatsAutresVehicules": False,
                "degatsObjets": False,
                "temoins": "",
            },
            "vehicules": [
                {
                    **MAELLE,
                    "pointDeChoc": "arriere-droit",
                    "degats": "Pare-chocs arrière rayé et déformé côté droit, feu arrière droit cassé",
                    "circonstances": [2, 14],
                    "observations": "La 208 était arrêtée derrière moi quand j’ai reculé.",
                },
                {
                    **_known_by_other(LUC),
                    "pointDeChoc": "avant-gauche",
                    "degats": "Coin avant gauche frotté",
                    "circonstances": [1],
                },
            ],
            "lecture": {
                "croquis": {"modele": "ligne-droite", "rues": {"ouest": "Avenue de Paris"}},
                "vehicules": [
                    {
                        "provenance": "est",
                        "manoeuvre": "recule",
                        "voie": "gauche",
                        "position": "dans-carrefour",
                        "pointDeChoc": "arriere-droit",
                        "circonstances": [2, 14],
                    },
                    {
                        "provenance": "ouest",
                        "manoeuvre": "arrete",
                        "voie": "gauche",
                        "position": "arret",
                        "pointDeChoc": "avant-gauche",
                        "circonstances": [1],
                    },
                ],
            },
            "photos": _niort_photo(
                [
                    {
                        "cx": 0.31,
                        "cy": 0.6,
                        "rx": 0.1,
                        "ry": 0.13,
                        "categorie": "degat",
                        "note": "Ma Clio : pare-chocs AR droit rayé et déformé, feu AR droit cassé",
                        "vehicule": "A",
                    },
                    {
                        "cx": 0.7,
                        "cy": 0.58,
                        "rx": 0.07,
                        "ry": 0.08,
                        "categorie": "degat",
                        "note": "208 : coin avant gauche frotté",
                        "vehicule": "B",
                    },
                ],
                "Vue d’ensemble, prise après avoir dégagé la rue",
                12,
            ),
        },
    ),
    Send(
        slug="luc-gautier-niort",
        sent_at="2026-04-23T18:41:00+02:00",
        arrival="live",
        declarant={
            "name": "Luc Gautier",
            "vehicle": "Peugeot 208 grise",
            "plate": "FV-352-JH",
            "contract": "AUTO-PRV-7916532",
        },
        other_party={
            "name": "Maëlle Verdier",
            "vehicle": "Renault Clio bleue",
            "plate": "GE-274-VP",
            "insurer": INSURER,
        },
        accident={"date": "2026-04-23", "time": "15:20", "place": "Niort (79000)"},
        scenario={
            "accident": "2026-04-23T15:20:00+02:00",
            "lieu": _niort_place(),
            "nbIndemnes": 2,
            "recit": (
                "Bonjour, pour la photo c’est moi qui ai fait demi-tour après, pour dégager la rue. "
                "Avant ça j’étais derrière la Clio, un peu sur sa droite, on était ds le même sens. "
                "Elle reculait de sa place. J’ai freiné mais ma 208 avançait encore un peu au "
                "moment du choc, j’étais pas à l’arrêt. Mon PC AVG a frotté son coin ARD. Pour le "
                "feu de la Clio j’ai pas regardé. On a pris la photo une fois garés."
            ),
            "constat": {
                "blesses": False,
                "degatsAutresVehicules": False,
                "degatsObjets": False,
                "temoins": "",
            },
            "vehicules": [
                {
                    **LUC,
                    "pointDeChoc": "avant-gauche",
                    "degats": "Pare-chocs avant gauche frotté",
                    "circonstances": [],
                    "observations": (
                        "Je n’étais pas à l’arrêt : je roulais encore doucement quand la Clio a "
                        "reculé."
                    ),
                },
                {
                    **_known_by_other(MAELLE),
                    "pointDeChoc": "arriere-droit",
                    "degats": "Arrière droit touché, feu non vérifié",
                    "circonstances": [2, 14],
                },
            ],
            "lecture": {
                "croquis": {"modele": "ligne-droite", "rues": {"ouest": "Avenue de Paris"}},
                "vehicules": [
                    {
                        "marque": None,
                        "provenance": "ouest",
                        "manoeuvre": "tout-droit",
                        "voie": "gauche",
                        "position": "dans-carrefour",
                        "pointDeChoc": "avant-gauche",
                        "circonstances": [],
                    },
                    {
                        "marque": None,
                        "provenance": "est",
                        "manoeuvre": "recule",
                        "voie": "gauche",
                        "position": "dans-carrefour",
                        "pointDeChoc": "arriere-droit",
                        "circonstances": [2, 14],
                    },
                ],
            },
            "photos": _niort_photo(
                [
                    {
                        "cx": 0.7,
                        "cy": 0.58,
                        "rx": 0.07,
                        "ry": 0.08,
                        "categorie": "degat",
                        "note": "Ma 208 : PC AVG frotté",
                        "vehicule": "A",
                    },
                    {
                        "cx": 0.31,
                        "cy": 0.6,
                        "rx": 0.1,
                        "ry": 0.13,
                        "categorie": "impact",
                        "note": "Coin AR droit de la Clio",
                        "vehicule": "B",
                    },
                ],
                "Photo prise une fois les deux voitures garées",
                25,
            ),
        },
    ),
)


def _free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def _wait(url: str, seconds: float = 60) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except Exception:
            time.sleep(0.4)
    raise RuntimeError(f"{url} did not answer within {seconds:.0f} s")


def _environment(**extra: str) -> dict[str, str]:
    """Constaquick without any Azure service: rules analysis, simulated e-mail."""
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("AZURE_", "ACS_", "APPLICATIONINSIGHTS_", "CONTENTUNDERSTANDING_"))
        and not k.startswith(("DOCINTEL_", "SPEECH_", "MAI_", "COURRIEL_"))
    }
    env.update(extra)
    return env


@contextmanager
def _process(args: list[str], cwd: Path, env: dict[str, str]) -> Iterator[subprocess.Popen]:
    proc = subprocess.Popen(
        args, cwd=cwd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True
    )
    try:
        yield proc
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


def _send(page: Any, send: Send, base: str) -> dict[str, Any]:
    page.goto(base + "/#/accueil")
    page.wait_for_load_state("networkidle")
    built = page.evaluate(BUILD, send.scenario)
    if built["ecarts"]:
        raise RuntimeError(f"{send.slug}: sketch and account disagree: {built['ecarts']}")
    page.goto(base + "/#/declarer")
    page.reload()
    page.wait_for_selector("#case-13 svg.croquis-svg", timeout=30_000)
    page.locator(".navigation-etapes").get_by_role("button", name="Envoyer à mon assureur").click()
    submit = page.get_by_role("button", name="Envoyer ma déclaration")
    submit.wait_for(timeout=15_000)
    page.wait_for_function(
        "() => { const b = [...document.querySelectorAll('button')]"
        ".find((x) => x.textContent.includes('Envoyer ma déclaration')); return b && !b.disabled; }",
        timeout=30_000,
    )
    with page.expect_response(
        lambda r: r.url.endswith("/api/envoi") and r.request.method == "POST", timeout=120_000
    ) as answer:
        submit.click()
    response = answer.value
    if response.status != 200:
        raise RuntimeError(f"{send.slug}: /api/envoi answered {response.status}: {response.text()}")
    page.get_by_text("Déclaration envoyée").first.wait_for(timeout=15_000)
    return {"built": built, "envoi": response.json()}


def _file(path: str, name: str, kind: str) -> dict[str, str]:
    """A file of the send, as a path under frontend/public/demo and the name it is uploaded with."""
    digest = hashlib.sha256((OUTPUT.parent / path).read_bytes()).hexdigest()
    return {"path": path, "name": name, "kind": kind, "sha256": digest}


def _write(send: Send, result: dict[str, Any], checkout: Path) -> dict[str, Any]:
    envoi = result["envoi"]
    folder = OUTPUT / send.slug
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    pdf = base64.b64decode(envoi["pdf"]["base64"])
    name = envoi["pdf"]["nom"]
    (folder / name).write_bytes(pdf)
    files = [_file(f"constaquick/{send.slug}/{name}", name, "declaration")]
    if send.scenario.get("demo"):
        # Every photo of Constaquick's demo case, as listed in the PDF photo annex.
        for photo in result["built"]["fichiers"]:
            shutil.copyfile(checkout / "public" / "demo" / photo, folder / photo)
            files.append(_file(f"constaquick/{send.slug}/{photo}", photo, "photo"))
    else:
        # The original photo (its SHA-256 is the one the PDF lists), shared with the motor demo.
        path = NIORT_PHOTO.relative_to(OUTPUT.parent).as_posix()
        files.append(_file(path, "photo-vue-ensemble.png", "photo"))
    if len(files) - 1 != result["built"]["photos"]:
        raise RuntimeError(
            f"{send.slug}: {len(files) - 1} photo files for {result['built']['photos']}"
        )
    accuse = envoi["accuse"]
    return {
        "id": send.slug,
        "reference": envoi["reference"],
        "sentAt": envoi["envoyeLe"],
        "arrival": send.arrival,
        "declarant": send.declarant,
        "otherParty": send.other_party,
        "accident": send.accident,
        "acknowledgement": {
            "insurer": accuse["assureur"],
            "caseNumber": accuse["dossier"],
            "receivedAt": accuse["recuLe"],
            "received": accuse["recu"],
            "toComplete": accuse["aCompleter"],
            "signaturesOnSite": accuse["nbSurPlace"],
            "nextSteps": accuse["suite"],
        },
        "pages": len(re.findall(rb"/Type\s*/Page(?!s)", pdf)),
        "files": files,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--constaquick", type=Path, required=True, help="Constaquick checkout")
    parser.add_argument("--api-port", type=int, default=3391)
    parser.add_argument("--web-port", type=int, default=5391)
    parser.add_argument(
        "--only",
        nargs="+",
        choices=[send.slug for send in SENDS],
        help="regenerate only these sends; the others keep their files, reference and manifest entry",
    )
    args = parser.parse_args()
    checkout = args.constaquick.resolve()
    if not (checkout / "server" / "envoi.ts").is_file() or not (checkout / "node_modules").is_dir():
        parser.error("--constaquick must point to a Constaquick checkout with node_modules")
    for port in (args.api_port, args.web_port):
        if not _free(port):
            parser.error(f"port {port} is busy")
    kept: dict[str, dict[str, Any]] = {}
    if args.only:
        previous = json.loads((OUTPUT / "manifest.json").read_text(encoding="utf-8"))
        kept = {d["id"]: d for d in previous["declarations"] if d["id"] not in args.only}
        missing = [s.slug for s in SENDS if s.slug not in args.only and s.slug not in kept]
        if missing:
            parser.error(f"no previous manifest entry for {', '.join(missing)}")

    from playwright.sync_api import sync_playwright

    node = shutil.which("node") or "node"
    base = f"http://127.0.0.1:{args.web_port}"
    api = f"http://127.0.0.1:{args.api_port}"
    entries: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as scratch:
        clock = Path(scratch) / "horloge.mjs"
        clock.write_text(CLOCK, encoding="utf-8")
        web_env = _environment(API_PROXY=api)
        vite = [node, "node_modules/vite/bin/vite.js", "--host", "127.0.0.1"]
        vite += ["--port", str(args.web_port), "--strictPort"]
        with _process(vite, checkout, web_env), sync_playwright() as p:
            _wait(base)
            browser = p.chromium.launch(headless=True)
            for send in SENDS:
                if send.slug in kept:
                    entries.append(kept[send.slug])
                    continue
                env = _environment(PORT=str(args.api_port), PREVAIQ_HORLOGE=send.sent_at)
                server = [node, "--import", clock.as_uri(), "--import", "./server/telemetry.ts"]
                with _process(server + ["server/index.ts"], checkout, env):
                    _wait(api + "/api/status")
                    context = browser.new_context(
                        locale="fr-FR",
                        timezone_id="Europe/Paris",
                        viewport={"width": 1280, "height": 900},
                    )
                    context.add_init_script(BROWSER_CLOCK % json.dumps(send.sent_at))
                    context.route(
                        "**" + PHOTO_ROUTE + "niort-scene.png",
                        lambda route: route.fulfill(
                            path=str(NIORT_PHOTO), content_type="image/png"
                        ),
                    )
                    page = context.new_page()
                    result = _send(page, send, base)
                    context.close()
                entry = _write(send, result, checkout)
                entries.append(entry)
                print(f"{send.slug}: {entry['reference']} ({entry['pages']} pages)", flush=True)
            browser.close()

    manifest = {
        "synthetic": True,
        "simulated": True,
        "source": "Constaquick POST /api/envoi (local run, no Azure service)",
        "generator": "scripts/generate_constaquick_envois.py",
        "insurer": INSURER,
        "declarations": entries,
    }
    (OUTPUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
