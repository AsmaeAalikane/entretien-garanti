"""Lecture des recommandations de matching déjà enregistrées."""

from typing import Any

from sqlalchemy import func, literal, select, true
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Candidature, MatchingResultat, Offre, Profil, Utilisateur
from app.schemas.matching import OffreRecommandee

MESSAGE_PROFIL_ABSENT = "Aucun profil CV n'est enregistré pour cet utilisateur."
MESSAGE_AUCUNE_RECOMMANDATION = (
    "Aucune recommandation disponible. Lancez le matching avec "
    "POST /api/v1/matching/lancer."
)


class ProfilMatchingIntrouvable(Exception):
    """Le compte ne possède pas de profil CV enregistré."""


def lister_recommandations(
    db: Session, user: Utilisateur, limit: int, offset: int
) -> dict[str, Any]:
    """Renvoie les meilleurs matchings persistés, sans relancer leur calcul."""
    profil = db.scalar(
        select(Profil).where(Profil.id_utilisateur == user.id_utilisateur)
    )
    if profil is None:
        raise ProfilMatchingIntrouvable(MESSAGE_PROFIL_ABSENT)

    requete = (
        select(
            MatchingResultat.id_matching.label("id_matching"),
            MatchingResultat.id_offre.label("id_offre"),
            Offre.titre.label("titre"),
            Offre.entreprise.label("entreprise"),
            Offre.ville.label("ville"),
            Offre.type_contrat.label("type_contrat"),
            Offre.mode_travail.label("mode_travail"),
            Offre.date_limite.label("date_limite"),
            Offre.url.label("url"),
            MatchingResultat.score_matching.label("score_matching"),
            MatchingResultat.explication_score.label("explication_score"),
            MatchingResultat.details.label("details"),
            Candidature.id_candidature.is_not(None).label("deja_candidat"),
        )
        .join(Offre, Offre.id_offre == MatchingResultat.id_offre)
        .outerjoin(
            Candidature,
            Candidature.id_matching == MatchingResultat.id_matching,
        )
        .where(
            MatchingResultat.id_profil == profil.id_profil,
            MatchingResultat.score_matching >= settings.SEUIL_MATCHING,
        )
        .order_by(
            MatchingResultat.score_matching.desc(),
            MatchingResultat.id_matching,
        )
    )
    plafond = user.formule.limite_offres
    if plafond != -1:
        requete = requete.limit(plafond)

    recommandations_plafonnees = requete.subquery("recommandations_plafonnees")
    page = (
        select(recommandations_plafonnees)
        .order_by(
            recommandations_plafonnees.c.score_matching.desc(),
            recommandations_plafonnees.c.id_matching,
        )
        .offset(offset)
        .limit(limit)
        .subquery("page_recommandations")
    )
    total = (
        select(func.count())
        .select_from(recommandations_plafonnees)
        .scalar_subquery()
    )
    singleton = select(literal(1).label("singleton")).subquery()
    resultat = db.execute(
        select(total.label("total"), page)
        .select_from(singleton.outerjoin(page, true()))
        .order_by(
            page.c.score_matching.desc().nullslast(),
            page.c.id_matching,
        )
    ).all()

    nombre_total = resultat[0].total if resultat else 0
    items = [
        OffreRecommandee(
            id_matching=ligne.id_matching,
            id_offre=ligne.id_offre,
            titre=ligne.titre,
            entreprise=ligne.entreprise,
            ville=ligne.ville,
            type_contrat=ligne.type_contrat,
            mode_travail=ligne.mode_travail,
            date_limite=ligne.date_limite,
            url=ligne.url,
            score_matching=ligne.score_matching,
            explication_score=ligne.explication_score,
            details=ligne.details,
            deja_candidat=ligne.deja_candidat,
        )
        for ligne in resultat
        if ligne.id_matching is not None
    ]
    return {
        "total": nombre_total,
        "limit": limit,
        "offset": offset,
        "items": items,
        "message": MESSAGE_AUCUNE_RECOMMANDATION if nombre_total == 0 else None,
    }
