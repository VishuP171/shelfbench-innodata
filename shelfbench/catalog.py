"""Product catalogue for ShelfBench.

All brands are invented. Each SKU has a body colour, an accent colour, a pack
shape, a nominal height (as a fraction of the shelf row height) and an MRP in
rupees. Some SKUs are deliberate *look-alikes*: same brand, same colours, only
the pack size text (and height) differs. They are only used in hard scenes.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class SKU:
    sku_id: str
    brand: str
    variant: str
    size: str
    category: str
    shape: str          # box | bottle | can | pouch
    body: tuple         # RGB
    accent: tuple       # RGB
    height: float       # fraction of usable row height
    price: int          # MRP in rupees
    lookalike_of: str | None = None

    @property
    def name(self) -> str:
        return f"{self.brand} {self.variant} {self.size}"

    @property
    def tag_name(self) -> str:
        return f"{self.brand} {self.variant} {self.size}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["name"] = self.name
        return d


CATALOG: list[SKU] = [
    # Nila - juices (bottles)
    SKU("NIL-MAN-1L", "Nila", "Mango", "1L", "juice", "bottle", (247, 148, 29), (40, 120, 40), 0.86, 99),
    SKU("NIL-GUA-1L", "Nila", "Guava", "1L", "juice", "bottle", (236, 92, 140), (40, 120, 40), 0.86, 95),
    SKU("NIL-MAN-500", "Nila", "Mango", "500ml", "juice", "bottle", (247, 148, 29), (40, 120, 40), 0.66, 55,
        lookalike_of="NIL-MAN-1L"),
    # Kavi - biscuits (boxes)
    SKU("KAV-GLU-200", "Kavi", "Glucose", "200g", "biscuits", "box", (250, 214, 30), (190, 30, 30), 0.62, 30),
    SKU("KAV-CHO-150", "Kavi", "Choco Cream", "150g", "biscuits", "box", (110, 62, 35), (240, 200, 140), 0.58, 40),
    SKU("KAV-GLU-400", "Kavi", "Glucose", "400g", "biscuits", "box", (250, 214, 30), (190, 30, 30), 0.80, 55,
        lookalike_of="KAV-GLU-200"),
    # Tara - soaps (small boxes)
    SKU("TAR-NEE-100", "Tara", "Neem", "100g", "soap", "box", (60, 160, 70), (255, 255, 255), 0.40, 38),
    SKU("TAR-ROS-100", "Tara", "Rose", "100g", "soap", "box", (200, 40, 90), (255, 255, 255), 0.40, 42),
    SKU("TAR-SAN-100", "Tara", "Sandal", "100g", "soap", "box", (205, 160, 100), (120, 60, 20), 0.40, 45),
    # Meera - tea (pouches)
    SKU("MEE-PRE-250", "Meera", "Premium Tea", "250g", "tea", "pouch", (150, 20, 30), (230, 180, 40), 0.70, 145),
    SKU("MEE-GRN-100", "Meera", "Green Tea", "100g", "tea", "pouch", (150, 210, 90), (30, 80, 30), 0.60, 160),
    SKU("MEE-MAS-250", "Meera", "Masala Tea", "250g", "tea", "pouch", (90, 40, 110), (230, 180, 40), 0.70, 150),
    # Surya - detergent (large boxes)
    SKU("SUR-LEM-1KG", "Surya", "Lemon", "1kg", "detergent", "box", (200, 230, 40), (20, 90, 180), 0.88, 120),
    SKU("SUR-ULT-1KG", "Surya", "Ultra", "1kg", "detergent", "box", (25, 90, 200), (255, 230, 0), 0.88, 135),
    SKU("SUR-LEM-500", "Surya", "Lemon", "500g", "detergent", "box", (200, 230, 40), (20, 90, 180), 0.64, 65,
        lookalike_of="SUR-LEM-1KG"),
    # Pavi - noodles (pouches / cans)
    SKU("PAV-MAS-70", "Pavi", "Masala Noodles", "70g", "noodles", "pouch", (255, 190, 60), (200, 30, 30), 0.50, 14),
    SKU("PAV-ATT-75", "Pavi", "Atta Noodles", "75g", "noodles", "pouch", (120, 130, 40), (255, 255, 255), 0.50, 20),
    SKU("PAV-CUP-70", "Pavi", "Cup Noodles", "70g", "noodles", "can", (230, 40, 40), (255, 255, 255), 0.56, 50),
]

BY_ID: dict[str, SKU] = {s.sku_id: s for s in CATALOG}
BY_NAME: dict[str, SKU] = {s.name.lower(): s for s in CATALOG}
BRANDS = sorted({s.brand for s in CATALOG})


def base_skus() -> list[SKU]:
    return [s for s in CATALOG if s.lookalike_of is None]


def lookalike_pairs() -> list[tuple[SKU, SKU]]:
    return [(BY_ID[s.lookalike_of], s) for s in CATALOG if s.lookalike_of]


def resolve_name(text: str) -> str | None:
    """Map a model's free-text product name back to a sku_id (lenient)."""
    if text is None:
        return None
    t = " ".join(str(text).lower().replace("-", " ").split())
    if t in BY_NAME:
        return BY_NAME[t].sku_id
    if t.upper() in BY_ID:
        return t.upper()
    # tolerant match: every token of the canonical name must appear
    best = None
    for s in CATALOG:
        toks = s.name.lower().replace("-", " ").split()
        if all(tok in t.split() for tok in toks):
            if best is None or len(s.name) > len(best.name):
                best = s
    return best.sku_id if best else None
