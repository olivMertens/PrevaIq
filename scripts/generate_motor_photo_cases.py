"""Rebuild the paired French forms, customer messages and answer sketches for the fraud demo.

Run `python -m scripts.generate_motor_photo_cases` from the repository root.
Keep the original generated PNGs intact, including their C2PA manifests.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path

from scripts.generate_seeded_demo_files import (
    PRV_AUTO,
    DocSpec,
    Fields,
    Note,
    Para,
    Section,
    render_pdf,
)

DIRECTORY = Path(__file__).resolve().parents[1] / "frontend" / "public" / "demo" / "motor"


@dataclass(frozen=True)
class Pose:
    """Plan view, in drawing units: +x to the driver's right, -y towards the nose."""

    body: str
    contact: tuple[int, int]
    heading: int  # Clockwise from up, independent of forward/reverse movement.
    motion: str

    def svg(self, colour: str) -> str:
        x, y = self.contact
        outline, nose = {
            "car": ("M-22 -42 L-20 -46 H20 L22 -42 V43 H-22 Z", -41),
            "van": ("M-25 -50 Q-25 -56 -19 -56 H19 Q25 -56 25 -50 V55 H-25 Z", -51),
            "bike": ("M-5 -34 H5 L11 -5 V16 L6 32 H-6 L-11 16 V-5 Z", -29),
        }[self.body]
        arrow = ""
        if self.motion != "stopped":
            rotation = {"forward": 0, "reverse": 180}[self.motion]
            arrow = (
                f'<path transform="rotate({rotation})" d="M0 12V-10M-5 -5L0 -10L5 -5" '
                'fill="none" stroke="white" stroke-width="3" stroke-linecap="round"/>'
            )
        return (
            f'<g transform="rotate({self.heading}) translate({-x} {-y})">'
            f'<path d="{outline}" fill="{colour}"/>'
            f'<path d="M0 {nose}l6 8h-12z" fill="white"/>{arrow}</g>'
        )


@dataclass(frozen=True)
class Scene:
    slug: str
    city: str
    postcode: str
    location: str
    date: str
    time: str
    reference: str
    policy: str
    owner: str
    vehicle: str
    plate: str
    third_party: str
    circumstances: str
    statements: tuple[str, str]
    consistent: str
    insured: Pose
    other: Pose
    message_intro: str
    messages: dict[str, str]

    def sketch(self) -> str:
        # Anchor the two local contact points at the same origin, not at the parked positions.
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 210" width="256" height="210">\n'
            '<g transform="translate(128 105)">\n'
            f"{self.insured.svg('#17395C')}\n{self.other.svg('#08756F')}\n"
            '<circle r="6" fill="#D94716" stroke="white" stroke-width="2"/>\n'
            "</g></svg>\n"
        )


SCENES = (
    Scene(
        "niort",
        "Niort",
        "79000",
        "Avenue de Paris, à proximité d’une place de stationnement",
        "23/04/2026",
        "15 h 20",
        "SIN-79-260423-18",
        "AUTO-PRV-7928146",
        "Maëlle Verdier",
        "Renault Clio V bleue, citadine de 2022",
        "GE-274-VP",
        "Luc Gautier, Peugeot 208 gris argent",
        "Je reculais au pas pour sortir de ma place. La Peugeot était arrêtée derrière "
        "moi, dans le même sens, en décalage par rapport à ma Clio. Les pare-chocs se "
        "sont touchés. Nous avons dégagé la voie et la Peugeot a fait demi-tour pour "
        "se garer face à moi avant la photo.",
        (
            "La Peugeot était décalée sur ma droite. Son avant gauche est frotté. Sur "
            "ma Clio, le pare-chocs est rayé et déformé à l’arrière droit et le feu "
            "arrière droit est cassé.",
            "La Peugeot était décalée sur ma gauche. Son avant droit est frotté. Sur "
            "ma Clio, le pare-chocs est rayé et déformé à l’arrière gauche et le feu "
            "arrière gauche est cassé.",
        ),
        "a",
        Pose("car", (20, 43), 0, "reverse"),
        Pose("car", (-20, -46), 0, "stopped"),
        "bjr, la 208 en face sur la photo c apres. on a dégagé la rue et il a fait "
        "demi tour pr se garer. au moment du choc il etait arreté derriere moi dans "
        "le meme sens. je reculais tt doucement de ma place, les parechocs ont touché.",
        {
            "a": "pour ma clio j’ai mis ARG... dsl je rectifie c ARD, pas gauche. "
            "PC rayé et déformé + feu ARD cassé. la 208 était un peu sur ma droite, "
            "son coin AVG est frotté.",
            "b": "pour ma clio j’ai mis ARD... dsl je rectifie c ARG, pas droite. "
            "PC rayé et déformé + feu ARG cassé. la 208 était un peu sur ma gauche, "
            "son coin AVD est frotté.",
            "c": "sur le papier j’ai noté « PC a drte » pdt qu’on se parlait au tel. "
            "je sais plus si il parlait du sien ou du mien ni si c la droite sur la "
            "photo. pr le feu je dois revérifier.",
        },
    ),
    Scene(
        "chauray",
        "Chauray",
        "79180",
        "Parking d’une zone commerciale, secteur du boulevard des Rochereaux",
        "09/06/2026",
        "17 h 05",
        "SIN-79-260609-32",
        "MOTO-PRV-7910237",
        "Léa Béraud",
        "Honda PCX 125 blanc, scooter de 2024",
        "GT-681-ND",
        "Bastien Moreau, voiture compacte à cinq portes",
        "Je roulais au pas dans l’allée. À ma droite, la voiture sortait en marche "
        "avant d’une place en épi, le nez légèrement tourné vers moi. Son angle avant "
        "droit a frotté l’arrière droit du scooter sous la selle. J’ai avancé un peu "
        "puis, à l’arrêt, mon pied a glissé et le scooter a basculé à droite. Après "
        "l’avoir relevé et mis sur béquille à l’écart, j’ai vu un rétroviseur fissuré, "
        "le carénage fendu et des traces blanches sur le pare-chocs de la voiture.",
        (
            "La voiture qui m’a heurtée est bleu foncé.",
            "La voiture qui m’a heurtée est rouge foncé.",
        ),
        "b",
        Pose("bike", (11, 16), 0, "forward"),
        Pose("car", (20, -46), -105, "forward"),
        "Le rétro fendu je l’ai vu une fois le scoot relevé sur la béquille a l’écart. "
        "Pour reprendre du début : je roulais au pas ds l’allée, le VL sortait de sa "
        "place en épi à ma droite en avançant un peu vers moi. Son coin AVD a frotté "
        "l’arriere droit du scoot sousla selle. J’ai avancé un peu et une fois a l’arret "
        "mon pied a glissé, il est tombé a droite. Carenage fendu, traces blanches "
        "sur le pare choc de la voiture.",
        {
            "a": "J’ai oublié la couleur du VL dans mon 1er msg, c’était bleu foncé.",
            "b": "J’ai oublié la couleur du VL dans mon 1er msg, c’était rouge foncé.",
        },
    ),
    Scene(
        "la-rochelle",
        "La Rochelle",
        "17000",
        "Voie de desserte du Vieux-Port",
        "07/07/2026",
        "09 h 40",
        "SIN-17-260707-14",
        "MOTO-PRV-1760142",
        "Mathis Lenoir",
        "Honda CB500F rouge, moto de 2022",
        "GB-353-XR",
        "Alice Brunet, fourgonnette blanche",
        "Je passais au pas à gauche de la fourgonnette stationnée dans le même sens "
        "que moi. En la longeant de trop près, j’ai senti le côté droit de ma moto "
        "frotter le bas de son flanc gauche, près de la porte avant. En m’écartant, "
        "j’ai perdu l’équilibre et la moto est tombée à gauche sur la chaussée. Une "
        "fois la moto relevée et mise sur béquille, j’ai vu le carter gauche éraflé.",
        (
            "La carrosserie blanche de la fourgonnette est intacte sur tout le côté "
            "gauche, sans enfoncement ni trace.",
            "Au bas du côté gauche de la fourgonnette, la tôle est enfoncée et porte "
            "des traces foncées au niveau des portes.",
        ),
        "b",
        Pose("bike", (11, -5), 0, "forward"),
        Pose("van", (-25, -5), 0, "stopped"),
        "Je complète pour le carter G de ma moto : éraflé, vu en la remettant sur "
        "béquille. C’est du coté ou elle est tombée par terre. Avant ça je passais "
        "au pas a gauche du fourgon blanc garé dans mon sens, un peu trop près. "
        "J’ai senti le coté D du 2RM frotter en bas du flanc G du fourgon vers sa "
        "porte av. C’est en m’écartant après que j’ai perdu l’équili bre et que "
        "la moto est tombée a gauche.",
        {
            "a": "Pour le fourgon, tout le coté G est intact, pas un creux ni une "
            "trace sur la tole blanche.",
            "b": "Pour le fourgon, coté G en bas au niveau des portes, la tole blanche "
            "est enfoncée avec des traces foncées.",
        },
    ),
    Scene(
        "nantes",
        "Nantes",
        "44300",
        "Carrefour résidentiel du quartier Nantes Erdre",
        "18/11/2026",
        "11 h 15",
        "SIN-44-261118-07",
        "AUTO-PRV-4402673",
        "Inès Renaud",
        "Volkswagen T-Cross jaune, SUV de 2023",
        "GQ-813-BV",
        "Théo Perrier, citadine noire",
        "Je traversais le carrefour tout droit. La citadine arrivait de la rue à ma "
        "gauche et commençait à tourner à sa droite, vers la rue d’où je venais. Son "
        "angle avant gauche a touché mon SUV puis elle a freiné. J’ai encore avancé "
        "avant de m’arrêter. Nous avons ensuite déplacé les voitures pour nous ranger. "
        "J’ai vu des traces jaunes sur le pare-chocs avant gauche de la citadine.",
        (
            "La porte avant gauche de mon SUV est enfoncée sous le rétroviseur. Des "
            "traces noires se prolongent jusqu’au début de la porte arrière gauche.",
            "Seul le pare-chocs arrière de mon SUV est marqué. Les deux portes du côté "
            "gauche sont restées intactes.",
        ),
        "a",
        Pose("car", (-22, -10), 0, "forward"),
        Pose("car", (-20, -46), 105, "forward"),
        "Re, les traces jaunes c sur le PC AVG de la petite noire. on avait déja bougé "
        "les 2 voitures quand on a pris la photo. Moi j’allais tt droit au carrefour, "
        "elle venait de la rue a ma gauche et tournait a SA droite vers la rue d’ou "
        "j’arrivais. son coin AVG a touché mon SUV, elle a freiné. j’ai encore avancé "
        "un peu avant de m’arreter.",
        {
            "a": "Sur le mien : portiere AVG enfoncée sous le rétro, les marques noires "
            "vont jusque sur le debut de la porte ARG.",
            "b": "Sur le mien : juste le parechoc AR marqué, rien d’autre. Les 2 portes "
            "a gauche sont intactes.",
        },
    ),
)


def declaration(scene: Scene, statement: str, *, message: bool = False) -> bytes:
    spec = DocSpec(
        "Déclaration de sinistre matériel",
        PRV_AUTO,
        scene.date,
        [("Sinistre", scene.reference), ("Contrat", scene.policy), ("Déclaré le", scene.date)],
        [
            Section("Véhicule assuré"),
            Fields(
                [
                    ("Assuré et conducteur", scene.owner),
                    ("Immatriculation", scene.plate),
                    ("Véhicule assuré", scene.vehicle),
                    ("Pays du sinistre", "France"),
                ]
            ),
            Section("Véhicule du tiers"),
            Para(scene.third_party + ". Coordonnées complémentaires à confirmer."),
            Section("Lieu et date de l’accident"),
            Fields(
                [
                    ("Commune", f"{scene.postcode} {scene.city}"),
                    ("Date et heure", f"{scene.date} à {scene.time}"),
                ]
            ),
            Para(scene.location + ". Aucun blessé signalé."),
            Section("Message de l’assuré" if message else "Récit de l’assuré"),
            Para(scene.message_intro if message else scene.circumstances, size=10),
            Para(statement, size=10),
            Section("Pièces transmises"),
            Para("Une vue d’ensemble des deux véhicules, prise après leur déplacement."),
            Note(
                "Déclaration unilatérale",
                "Le constat contradictoire et le devis ne sont pas joints. "
                "La responsabilité et le montant des réparations restent à établir.",
            ),
        ],
        subtitle="Exercice fictif • Ne vaut ni constat signé ni demande d’indemnisation.",
    )
    return render_pdf(spec, scene.reference)


def write_two_claims(niort: Scene) -> dict:
    """Reuse the Clio's message A, not another version of the same driver's account."""
    peugeot = replace(
        niort,
        time="15 h 22 environ",
        reference="SIN-79-260423-27",
        policy="AUTO-PRV-7916532",
        owner="Luc Gautier",
        vehicle="Peugeot 208 gris argent, citadine de 2020",
        plate="FV-352-JH",
        third_party=f"{niort.owner}, Renault Clio V bleue, {niort.plate}",
        message_intro=(
            "Bonjour, pour la photo c’est moi qui ai fait demi-tour après, pour dégager la rue. "
            "Avant ça j’étais derrière la Clio, un peu sur sa droite, on était ds le même sens. "
            "Elle reculait de sa place. J’ai freiné mais ma 208 avançait encore un peu "
            "au moment du choc, j’étais pas à l’arrêt."
        ),
    )
    account = (
        "Mon PC AVG a frotté son coin ARD. Pour le feu de la Clio j’ai pas regardé. "
        "On a pris la photo une fois garés."
    )
    (DIRECTORY / niort.slug / "message-208.pdf").write_bytes(
        declaration(peugeot, account, message=True)
    )
    return {
        "photo": f"{niort.slug}/scene.png",
        "claims": [
            {
                "owner": driver.owner,
                "vehicle": driver.vehicle,
                "reference": driver.reference,
                "pdf": f"{niort.slug}/{filename}",
                "excerpt": driver.message_intro,
            }
            for driver, filename in ((niort, "message-a.pdf"), (peugeot, "message-208.pdf"))
        ],
    }


def main() -> None:
    manifest = {"synthetic": True, "generator": "GitHub Copilot", "scenes": []}
    sketches = DIRECTORY / "corrections"
    sketches.mkdir(exist_ok=True)
    for scene in SCENES:
        folder = DIRECTORY / scene.slug
        image = (folder / "scene.png").read_bytes()
        (sketches / f"{scene.slug}.svg").write_text(scene.sketch(), encoding="utf-8")
        for variant, statement in zip(("a", "b"), scene.statements, strict=True):
            (folder / f"declaration-{variant}.pdf").write_bytes(declaration(scene, statement))
        for variant, statement in scene.messages.items():
            (folder / f"message-{variant}.pdf").write_bytes(
                declaration(scene, statement, message=True)
            )
        manifest["scenes"].append(
            {
                "id": scene.slug,
                "city": scene.city,
                "postcode": scene.postcode,
                "photoSha256": hashlib.sha256(image).hexdigest(),
                "consistent": scene.consistent,
                "messageVariants": list(scene.messages),
                "messagePreview": scene.message_intro.partition(". ")[0] + ".",
            }
        )
    manifest["comparison"] = write_two_claims(next(s for s in SCENES if s.slug == "niort"))
    (DIRECTORY / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
