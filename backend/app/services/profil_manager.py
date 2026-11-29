"""Services de mise à jour des profils importés depuis un CV."""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session

from app.models import Candidature, MatchingResultat, Profil

# Champs JSONB de ParsedCVSchema (app/nlp/schemas/cv_schema.py) : métadonnées et profil (ProfilCV).
CHAMPS_JSONB_PROFIL = (
    "metadata_ingestion",
    "profil",
)


def remplacer_donnees_profil(
    db: Session, profil: Profil, donnees: Mapping[str, Any]
) -> Profil:
    """Remplace les champs JSONB et invalide les matchings non associés à une candidature.

    ``donnees`` : un ParsedCVSchema en dictionnaire, ex. ``cv.model_dump(mode="json")``.
    """
    for champ in CHAMPS_JSONB_PROFIL:
        setattr(profil, champ, donnees.get(champ))
    profil.date_mise_a_jour = datetime.now()

    candidature_existe = exists(
        select(Candidature.id_candidature).where(
            Candidature.id_matching == MatchingResultat.id_matching
        )
    )
    db.execute(
        delete(MatchingResultat)
        .where(
            MatchingResultat.id_profil == profil.id_profil,
            ~candidature_existe,
        )
        .execution_options(synchronize_session=False)
    )
    return profil
