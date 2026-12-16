"""Read the room labels of a drawn plan: names in French or English, declared areas.

An architect's plan names its rooms in the language of the site and with its own
abbreviations: ``Chambre 1``, ``SdB``, ``Dgt``, ``Cuisine / Salon / Séjour``. A
generator writes ``bedroom`` or ``living_room``. This module maps both to one closed
set of room types, so that a :class:`~archlux.types.Regulation` can attach a minimum
area to each.

It also reads the area printed under a label (``S 12,16 m2``, ``12.16 m²``). The
declared area is not used by the solver: it is a check of the reading, compared with
the area measured on the drawing.

Exterior spaces (terrace, porch, balcony, garden) are recognized and set aside: they
are outside the heated envelope, so they are not part of the tiling.
"""

from __future__ import annotations

import re
import unicodedata

from archlux.types import Regulation

__all__ = [
    "EXTERIOR_TYPES",
    "ROOM_TYPES",
    "declared_area",
    "french_house_regulation",
    "room_type_of",
]

ROOM_TYPES: tuple[str, ...] = (
    "living_kitchen",
    "living_room",
    "kitchen",
    "dining",
    "bedroom",
    "bathroom",
    "wc",
    "hallway",
    "entry",
    "storage",
    "laundry",
    "office",
    "garage",
    "shaft",
    "stairs",
)
"""Interior room types this reader can return."""

EXTERIOR_TYPES: tuple[str, ...] = ("terrace", "porch", "balcony", "garden")
"""Spaces outside the heated envelope, never part of the tiling."""

# Ordered: the first pattern that matches wins. Combined rooms come first, so that
# "Cuisine / Salon / Sejour" is not read as a kitchen. Patterns are matched on the
# label lowered and stripped of accents.
_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"(cuisine|kitchen).*(salon|sejour|living|lounge)", "living_kitchen"),
    (r"(salon|sejour|living|lounge).*(cuisine|kitchen)", "living_kitchen"),
    (r"\b(open[ -]?plan|piece de vie|great room)\b", "living_kitchen"),
    (r"\b(salon|sejour|living|lounge|family room)\b", "living_room"),
    (r"\b(cuisine|kitchen|kitchenette)\b", "kitchen"),
    (r"\b(salle a manger|dining)\b", "dining"),
    (r"\b(chambre|ch|bedroom|bed|master|suite|nursery)\b", "bedroom"),
    (r"\b(sdb|sde|salle de bains?|salle d'eau|bath(room)?|shower|ensuite)\b", "bathroom"),
    (r"\b(wc|toilettes?|toilet|powder room|lavatory)\b", "wc"),
    (r"\b(dgt|degagement|couloir|circulation|hall(way)?|corridor|landing)\b", "hallway"),
    (r"\b(entree|sas|vestibule|foyer|entry|entrance)\b", "entry"),
    (r"\b(cellier|placard|rangement|debarras|dressing|storage|closet|pantry)\b", "storage"),
    (r"\b(buanderie|laverie|laundry|utility)\b", "laundry"),
    (r"\b(bureau|office|study|studio)\b", "office"),
    (r"\b(garage|carport)\b", "garage"),
    (r"\b(gaine|technique|chaufferie|shaft|plant room|boiler)\b", "shaft"),
    (r"\b(escalier|stairs?|staircase)\b", "stairs"),
    (r"\b(terrasse|terrace|patio|deck)\b", "terrace"),
    (r"\b(porche|porch|auvent)\b", "porch"),
    (r"\b(balcon|balcony|loggia)\b", "balcony"),
    (r"\b(jardin|garden|yard)\b", "garden"),
)

_AREA = re.compile(r"(?:\bs\s*[:=]?\s*)?(\d+(?:[.,]\d+)?)\s*m(?:2|²)\b")


def _fold(text: str) -> str:
    """Lower-case ``text`` and strip its accents and underscores.

    Parameters
    ----------
    text : str
        A label.

    Returns
    -------
    str
        The label, comparable with the patterns.
    """
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"[_\s]+", " ", plain.lower()).strip()


def room_type_of(label: str) -> str | None:
    """Room type named by a label, in French or English.

    Parameters
    ----------
    label : str
        Free text, for example ``"Chambre 1"``, ``"SdB"``, ``"Cuisine / Salon / Séjour"``
        or ``"living_room"``.

    Returns
    -------
    str or None
        One of :data:`ROOM_TYPES` or :data:`EXTERIOR_TYPES`, or ``None`` if the label names
        no known room.

    Examples
    --------
    >>> room_type_of("Cuisine / Salon / Séjour"), room_type_of("SdB"), room_type_of("Dgt 1")
    ('living_kitchen', 'bathroom', 'hallway')
    >>> room_type_of("Terrasse couverte"), room_type_of("blah") is None
    ('terrace', True)
    """
    folded = _fold(label)
    if folded in ROOM_TYPES or folded.replace(" ", "_") in ROOM_TYPES + EXTERIOR_TYPES:
        return folded.replace(" ", "_")
    for pattern, room_type in _PATTERNS:
        if re.search(pattern, folded):
            return room_type
    return None


def declared_area(text: str) -> float | None:
    """Area printed in a label, in square metres.

    Parameters
    ----------
    text : str
        Free text, for example ``"S 12,16 m2"`` or ``"Bedroom 12.5 m²"``.

    Returns
    -------
    float or None
        The area, or ``None`` if the text carries none.

    Examples
    --------
    >>> declared_area("S 12,16 m2"), declared_area("Kitchen 9.5 m²"), declared_area("WC")
    (12.16, 9.5, None)
    """
    match = _AREA.search(_fold(text))
    return float(match.group(1).replace(",", ".")) if match else None


def french_house_regulation(*, min_width: float = 0.60) -> Regulation:
    """Minimum areas of a French single-family house, per room type.

    The values follow the décret n° 2002-120 on decent housing (main room at least
    9 m², counted here for every bedroom), with common practice for the rest. They are
    a test preset, not legal advice.

    Parameters
    ----------
    min_width : float, optional
        Smallest side of any rectangle, in metres. The default keeps a WC (about 0.9 m
        wide) and a technical shaft feasible.

    Returns
    -------
    Regulation
        The preset.
    """
    return Regulation(
        min_areas=(
            ("living_kitchen", 20.0),
            ("living_room", 14.0),
            ("kitchen", 4.0),
            ("bedroom", 9.0),
            ("bathroom", 3.0),
            ("wc", 1.0),
            ("office", 6.0),
            ("garage", 12.0),
        ),
        min_width=min_width,
    )
