"""Charge les offres fictives de démonstration (data/offres_demo.json) dans la base.

Usage (depuis le dossier backend) :
    python scripts/charger_offres_demo.py [chemin/vers/offres.json]

Le chargement est idempotent : une offre déjà présente (même source et référence) est mise à jour.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.database.session import SessionLocal  # noqa: E402
from app.schemas.offer_schema import NormalizedOffer  # noqa: E402
from app.services.matching_persistence import sauvegarder_offres_collectees  # noqa: E402

FICHIER_PAR_DEFAUT = _BACKEND_DIR.parent / "data" / "offres_demo.json"


def charger(chemin: Path) -> int:
    offres = [NormalizedOffer.model_validate(o) for o in json.loads(chemin.read_text(encoding="utf-8"))]
    db = SessionLocal()
    try:
        lignes = sauvegarder_offres_collectees(db, offres)
        db.flush()
        ids = {ligne.id_offre for ligne in lignes}
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    return len(ids)


if __name__ == "__main__":
    chemin = Path(sys.argv[1]) if len(sys.argv) > 1 else FICHIER_PAR_DEFAUT
    if not chemin.is_file():
        sys.exit(f"Fichier introuvable : {chemin}")
    print(f"{charger(chemin)} offre(s) enregistrée(s).")
