"""Fictitious French motor claims shared by the workbench, Customer 360, SQL and PDFs.

Dates are ISO, amounts are in EUR including VAT. The claim number printed on the
documents is distinct from the stable internal SQL key (SIN-AUTO-nnn).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


def french_date(value: str) -> str:
    return date.fromisoformat(value).strftime("%d/%m/%Y")


def euros(value: int) -> str:
    return f"{value:,}".replace(",", " ") + ",00 €"


@dataclass(frozen=True)
class Customer:
    id: str
    title: str
    last: str
    first: str
    born: str
    street: str
    postcode: str
    city: str
    phone: str
    since: str
    tags: tuple[str, ...]

    @property
    def name(self) -> str:
        return f"{self.last} {self.first}"

    @property
    def address(self) -> str:
        return f"{self.street}, {self.postcode} {self.city}"

    @property
    def email(self) -> str:
        return f"{self.first}.{self.last}@example.fr".lower().replace("é", "e")


@dataclass(frozen=True)
class Policy:
    number: str
    product: str
    start: str
    end: str
    annual_premium: int
    deductible: int
    limit: int

    @property
    def period(self) -> str:
        return f"Du {french_date(self.start)} au {french_date(self.end)}"


@dataclass(frozen=True)
class Vehicle:
    kind: str
    make: str
    model: str
    year: int
    plate: str

    @property
    def label(self) -> str:
        return f"{self.make} {self.model} ({self.year})"


@dataclass(frozen=True)
class Damage:
    location: str
    parts: tuple[str, ...]
    severity: str
    damage_types: tuple[str, ...]
    description: str


@dataclass(frozen=True)
class MotorClaim:
    app_id: str
    number: str
    customer: Customer
    vehicle: Vehicle
    policy: Policy
    loss: str
    created_at: str
    summary: str
    files: tuple[str, ...]
    amount: int | None
    amount_file: str | None
    status: str
    liability: str
    agent: str | None
    areas: tuple[Damage, ...] = ()
    closed: str | None = None
    recovery: str | None = None
    warnings: tuple[str, ...] = ()
    estimate_received: str | None = None

    @property
    def declaration(self) -> str:
        return self.created_at[:10]

    @property
    def risk(self) -> str:
        if self.status == "error":
            return "unknown"
        return "high" if self.status == "under_investigation" else "low"

    @property
    def deductible(self) -> int:
        """A fully recovered third-party loss leaves no charge for the insured."""
        return 0 if self.liability == "tiers" else self.policy.deductible

    @property
    def paid(self) -> int | None:
        if not self.closed or self.amount is None:
            return None
        return max(0, self.amount - self.deductible)


MOTOR_CLAIMS = (
    MotorClaim(
        "app-sc-auto-001",
        "SIN-AG-241118-01",
        Customer(
            "PRV-007",
            "M.",
            "GARCIA",
            "Antonio",
            "1983-02-19",
            "12 rue Bayard",
            "31000",
            "Toulouse",
            "+33 6 39 98 90 26",
            "2020-03-15",
            ("auto", "recours"),
        ),
        Vehicle("hatchback", "Renault", "Clio V", 2021, "FG-472-MK"),
        Policy(
            "AUTO-PRV-7724519", "Auto Tous Risques", "2024-03-01", "2025-02-28", 890, 300, 50000
        ),
        "2024-11-15",
        "2024-11-18T14:32:00Z",
        "Collision arrière au feu rouge à Toulouse. Tiers identifié, recours intégral.",
        (
            "constat_amiable.pdf",
            "rapport_police.pdf",
            "photo_pare_chocs_arriere.jpg",
            "photo_coffre.jpg",
            "devis_reparation.pdf",
        ),
        1900,
        "devis_reparation.pdf",
        "completed",
        "tiers",
        "Dupont Marie",
        (
            Damage(
                "rear",
                ("rear_bumper",),
                "moderate",
                ("dent", "crack"),
                "Pare-chocs arrière déformé et fissuré avec transfert de peinture.",
            ),
            Damage(
                "trunk",
                ("trunk_lid",),
                "minor",
                ("dent", "scratch"),
                "Bord inférieur du hayon plié, peinture écaillée.",
            ),
            Damage(
                "rear",
                ("rear_panel",),
                "minor",
                ("dent",),
                "Remplacement de la traverse arrière prévu au devis.",
            ),
        ),
        closed="2024-12-20",
        recovery="2025-02-15",
    ),
    MotorClaim(
        "app-pp-auto-001",
        "SIN-AT-241203-01",
        Customer(
            "PRV-025",
            "M.",
            "ARNAUD",
            "Thierry",
            "1979-11-11",
            "27 rue de la Hache",
            "54000",
            "Nancy",
            "+33 6 39 98 04 62",
            "2023-08-01",
            ("auto", "investigation"),
        ),
        Vehicle("sedan", "BMW", "Série 3 320d", 2022, "GH-892-LP"),
        Policy(
            "AUTO-PRV-2538714", "Auto Tous Risques", "2024-01-15", "2025-01-14", 1250, 600, 50000
        ),
        "2024-12-01",
        "2024-12-03T11:48:00Z",
        "Impact frontal sur la RN57 près de Nancy. Antériorité et raccord arrière à vérifier.",
        (
            "constat_amiable.pdf",
            "photo_dommages_avant.jpg",
            "photo_dommages_lateral.jpg",
            "devis_reparation.pdf",
            "facture_remorquage.pdf",
        ),
        14500,
        "devis_reparation.pdf",
        "under_investigation",
        "na",
        "Lefranc Pascal",
        (
            Damage(
                "front",
                ("front_bumper",),
                "severe",
                ("crack", "missing_part"),
                "Bouclier avant fragmenté et détaché des fixations.",
            ),
            Damage("hood", ("hood",), "severe", ("crushed",), "Capot plié en V."),
            Damage(
                "front",
                ("grille", "front_crossmember"),
                "severe",
                ("crushed", "crack"),
                "Calandre brisée et traverse avant repoussée.",
            ),
            Damage(
                "front",
                ("headlight_left", "headlight_right"),
                "moderate",
                ("crack",),
                "Deux blocs optiques fissurés ; optique gauche partiellement délogée.",
            ),
            Damage(
                "front",
                ("front_fender_left", "front_fender_right"),
                "moderate",
                ("dent",),
                "Plis de contrainte sur les deux ailes avant. Rayures anciennes exclues.",
            ),
        ),
        warnings=(
            "Dommages antérieurs à distinguer du choc frontal.",
            "Raccord peinture arrière hors zone d’impact à justifier.",
        ),
    ),
    MotorClaim(
        "app-auto-003",
        "SIN-TB-250612-01",
        Customer(
            "PRV-003",
            "M.",
            "BERNARD",
            "Thomas",
            "2001-03-02",
            "8 rue Garibaldi",
            "69006",
            "Lyon",
            "+33 6 39 98 13 97",
            "2022-07-22",
            ("jeune-conducteur", "auto"),
        ),
        Vehicle("hatchback", "Peugeot", "208", 2023, "FS-234-AB"),
        Policy(
            "AUTO-PRV-3318460", "Auto Tous Risques", "2025-04-01", "2026-03-31", 950, 400, 30000
        ),
        "2025-06-11",
        "2025-06-12T16:20:00Z",
        "En reculant sur le parking de la Part-Dieu à Lyon, l’assuré accroche une voiture garée.",
        ("constat_amiable.pdf", "photo_aile_droite.jpg", "devis_carrosserie.pdf"),
        980,
        "devis_carrosserie.pdf",
        "completed",
        "assure",
        "Martin Claire",
        (
            Damage(
                "front_right",
                ("front_fender_right",),
                "minor",
                ("scratch", "dent"),
                "Aile avant droite rayée sur 40 cm et légèrement enfoncée.",
            ),
            Damage(
                "front_right",
                ("front_bumper",),
                "minor",
                ("dent",),
                "Angle droit du pare-chocs avant déformé.",
            ),
        ),
        closed="2025-06-28",
    ),
    MotorClaim(
        "app-auto-004",
        "SIN-NL-251008-01",
        Customer(
            "PRV-010",
            "Mme",
            "LEFEBVRE",
            "Nathalie",
            "1980-01-13",
            "19 rue Solférino",
            "59000",
            "Lille",
            "+33 6 39 98 28 84",
            "2018-04-18",
            ("auto", "bris-de-glace"),
        ),
        Vehicle("suv", "Citroën", "C3 Aircross", 2020, "EK-567-CD"),
        Policy("AUTO-PRV-4410276", "Auto Tous Risques", "2025-05-01", "2026-04-30", 780, 0, 50000),
        "2025-10-05",
        "2025-10-08T09:00:00Z",
        "Projection de gravillons sur l’A1. Remplacement du pare-brise sans franchise.",
        ("declaration_bris_glace.pdf", "facture_carglass.pdf"),
        620,
        "facture_carglass.pdf",
        "completed",
        "na",
        "Durand Paul",
        (
            Damage(
                "windshield",
                ("windshield",),
                "moderate",
                ("crack",),
                "Fissure de 30 cm côté conducteur, remplacement et calibrage facturés.",
            ),
        ),
        closed="2025-10-22",
    ),
    MotorClaim(
        "app-auto-005",
        "SIN-FR-260218-01",
        Customer(
            "PRV-011",
            "M.",
            "ROUX",
            "Frédéric",
            "1986-06-27",
            "6 rue Victor Hugo",
            "33000",
            "Bordeaux",
            "+33 6 39 98 35 09",
            "2022-09-01",
            ("auto", "vol"),
        ),
        Vehicle("hatchback", "Volkswagen", "Golf 8 GTD", 2021, "FT-890-EF"),
        Policy(
            "AUTO-PRV-5172938", "Auto Vol et Incendie", "2025-10-01", "2026-09-30", 520, 500, 25000
        ),
        "2026-02-15",
        "2026-02-18T07:30:00Z",
        "Vol à Bordeaux. Véhicule retrouvé le 17/02 à Mérignac. Expertise du 20/02/2026.",
        ("depot_plainte.pdf", "photo_vehicule_retrouve.jpg", "rapport_expert.pdf"),
        4800,
        "rapport_expert.pdf",
        "under_investigation",
        "na",
        "Moreau Jean",
        (
            # No panel names or catalogue entry for the locking system in the expert report.
            Damage(
                "unknown",
                (),
                "moderate",
                ("scratch",),
                "Rayures sur quatre éléments des flancs, panneaux non précisés.",
            ),
            Damage(
                "unknown",
                (),
                "severe",
                ("missing_part",),
                "Colonne de direction forcée, antivol cassé, barillet conducteur arraché.",
            ),
        ),
        warnings=("Vitrages intacts, mode d’effraction à préciser.", "550 km en deux jours."),
        estimate_received="2026-02-20",
    ),
    MotorClaim(
        "app-auto-006",
        "SIN-EV-250814-01",
        Customer(
            "PRV-018",
            "Mme",
            "VINCENT",
            "Émilie",
            "1990-12-01",
            "15 rue de France",
            "06000",
            "Nice",
            "+33 6 39 98 47 31",
            "2021-03-15",
            ("auto", "recours"),
        ),
        Vehicle("suv", "Toyota", "Yaris Cross", 2023, "GH-123-IJ"),
        Policy(
            "AUTO-PRV-6024517", "Auto Tous Risques", "2025-02-01", "2026-01-31", 720, 300, 50000
        ),
        "2025-08-12",
        "2025-08-14T11:00:00Z",
        "Accrochage sur la Promenade des Anglais à Nice. Le tiers change de file.",
        ("constat_amiable.pdf",),
        1350,
        "constat_amiable.pdf",
        "completed",
        "tiers",
        "Blanc Sophie",
        (
            Damage(
                "right_side",
                ("front_door_right",),
                "moderate",
                ("scratch", "dent"),
                "Portière avant droite rayée ; le devis prévoit trois heures de débosselage "
                "et de préparation.",
            ),
            Damage(
                "right_side",
                ("mirror_right",),
                "moderate",
                ("crack",),
                "Rétroviseur extérieur droit cassé.",
            ),
        ),
        closed="2025-09-20",
        recovery="2025-11-20",
    ),
    MotorClaim(
        "app-auto-007",
        "SIN-CF-251201-01",
        Customer(
            "PRV-012",
            "Mme",
            "FOURNIER",
            "Camille",
            "1992-09-05",
            "17 avenue de la Marne",
            "33700",
            "Mérignac",
            "+33 6 39 98 83 50",
            "2021-06-15",
            ("santé", "auto"),
        ),
        Vehicle("suv", "Peugeot", "2008", 2021, "GB-318-TC"),
        Policy(
            "AUTO-PRV-7350184", "Auto Tous Risques", "2025-07-01", "2026-06-30", 740, 600, 25000
        ),
        "2025-11-28",
        "2025-12-01T08:30:00Z",
        "Déclaration numérisée illisible, nouvelle copie demandée.",
        ("declaration_sinistre.pdf",),
        None,
        None,
        "error",
        "na",
        None,
    ),
    MotorClaim(
        "app-auto-008",
        "SIN-CR-260322-01",
        Customer(
            "PRV-023",
            "M.",
            "RENARD",
            "Christophe",
            "1976-08-14",
            "7 rue Ampère, ZA de la Croix-Blanche",
            "49070",
            "Beaucouzé",
            "+33 6 39 98 59 68",
            "2019-02-01",
            ("flotte-auto", "professionnel"),
        ),
        Vehicle("car", "Renault", "Kangoo", 2022, "HJ-456-KL"),
        Policy("FLT-PRO-2024-0318", "Flotte Pro 5+", "2026-03-01", "2027-02-28", 4200, 500, 150000),
        "2026-03-20",
        "2026-03-22T15:45:00Z",
        "Livraison : collision contre un poteau en marche arrière. Validation flotte en attente.",
        ("declaration_flotte.pdf", "photos_dommages.zip"),
        1680,
        "declaration_flotte.pdf",
        "pending",
        "assure",
        "Moreau Jean",
        (
            Damage(
                "rear_right",
                ("rear_bumper",),
                "moderate",
                ("crack",),
                "Angle du pare-chocs arrière fendu.",
            ),
            Damage(
                "rear",
                ("tail_light_left", "tail_light_right"),
                "moderate",
                ("crack",),
                "Deux blocs de feux arrière prévus au devis de la flotte.",
            ),
        ),
    ),
    MotorClaim(
        "app-auto-009",
        "SIN-JP-260406-01",
        Customer(
            "PRV-031",
            "Mme",
            "PERRIN",
            "Jade",
            "1996-05-12",
            "18 rue des Tilleuls",
            "34000",
            "Montpellier",
            "+33 6 39 98 61 07",
            "2024-04-01",
            ("deux-roues", "scooter"),
        ),
        Vehicle("scooter", "Honda", "PCX 125", 2024, "GW-624-RD"),
        Policy(
            "MOTO-PRV-3102458", "Scooter Tous Risques", "2026-04-01", "2027-03-31", 315, 150, 5000
        ),
        "2026-04-04",
        "2026-04-06T10:15:00Z",
        "À Montpellier, perte d’équilibre à l’arrêt sur une chaussée en dévers. "
        "Le scooter tombe sur le côté droit, sans tiers ni blessé.",
        ("declaration_sinistre.pdf", "devis_reparation.pdf"),
        396,
        "devis_reparation.pdf",
        "completed",
        "assure",
        "Martin Claire",
        (
            Damage(
                "right_side",
                ("fairing_right",),
                "moderate",
                ("scratch", "crack"),
                "Carénage latéral droit rayé et fissuré au niveau d’une fixation.",
            ),
            Damage(
                "front_right",
                ("mirror_right",),
                "moderate",
                ("shattered",),
                "Glace du rétroviseur droit brisée.",
            ),
        ),
        closed="2026-04-17",
        estimate_received="2026-04-07",
    ),
    MotorClaim(
        "app-auto-010",
        "SIN-HD-260519-01",
        Customer(
            "PRV-032",
            "M.",
            "DELMAS",
            "Hugo",
            "1989-10-21",
            "24 rue des Ormes",
            "44000",
            "Nantes",
            "+33 6 39 98 63 08",
            "2023-06-01",
            ("deux-roues", "moto"),
        ),
        Vehicle("motorcycle", "Honda", "CB500F", 2022, "GG-518-VD"),
        Policy("MOTO-PRV-3206871", "Moto Tous Risques", "2025-06-01", "2026-05-31", 565, 300, 8000),
        "2026-05-18",
        "2026-05-19T13:20:00Z",
        "À Nantes, glissade à faible vitesse sur des gravillons en sortie de virage. "
        "Chute côté gauche sans tiers ni blessé. Moto immobilisée en attente d’expertise.",
        ("declaration_sinistre.pdf", "devis_reparation.pdf"),
        1080,
        "devis_reparation.pdf",
        "pending",
        "assure",
        "Blanc Sophie",
        (
            Damage(
                "front_left",
                ("lever_left", "mirror_left"),
                "moderate",
                ("crack",),
                "Levier d’embrayage cassé et coque du rétroviseur gauche fendue.",
            ),
            Damage(
                "left_side", ("footrest_left",), "moderate", ("dent",), "Repose-pied gauche tordu."
            ),
            Damage(
                "left_side",
                ("engine_cover_left",),
                "moderate",
                ("scratch", "crack"),
                "Carter moteur gauche râpé et fissuré, étanchéité à contrôler.",
            ),
        ),
        estimate_received="2026-05-20",
    ),
)

MOTOR_BY_ID = {case.app_id: case for case in MOTOR_CLAIMS}
