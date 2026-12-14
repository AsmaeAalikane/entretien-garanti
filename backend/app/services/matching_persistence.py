"""Persistance SQL des offres collectées et des résultats de matching (rôle E3)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Candidature, MatchingResultat, Offre, Profil
from app.schemas.matching import ResultatMatching
from app.services.application_manager import verifier_eligibilite_postulation


def _valeur(objet: Any, *noms: str, defaut: Any = None) -> Any:
    for nom in noms:
        if isinstance(objet, Mapping) and nom in objet:
            valeur = objet[nom]
        else:
            valeur = getattr(objet, nom, None)
        if valeur not in (None, "", [], {}):
            return valeur
    return defaut


def _date(objet: Any, *noms: str) -> date | None:
    valeur = _valeur(objet, *noms)
    if valeur is None:
        return None
    if isinstance(valeur, datetime):
        return valeur.date()
    if isinstance(valeur, date):
        return valeur
    if isinstance(valeur, str):
        try:
            return date.fromisoformat(valeur[:10])
        except ValueError:
            return None
    return None


def _datetime(objet: Any, *noms: str) -> datetime | None:
    valeur = _valeur(objet, *noms)
    if valeur is None:
        return None
    if isinstance(valeur, date) and not isinstance(valeur, datetime):
        return datetime.combine(valeur, datetime.min.time())
    if isinstance(valeur, str):
        try:
            valeur = datetime.fromisoformat(valeur.replace("Z", "+00:00"))
        except ValueError as erreur:
            raise ValueError(
                "La date de collecte doit être au format ISO-8601."
            ) from erreur
    if not isinstance(valeur, datetime):
        raise ValueError("La date de collecte doit être une date ISO-8601.")
    if valeur.tzinfo is not None:
        valeur = valeur.astimezone(timezone.utc).replace(tzinfo=None)
    return valeur


def _competences(objet: Any) -> dict[str, list[str]]:
    obligees = _valeur(objet, "competences_exigees", "competences_demandees", defaut=[]) or []
    souhaitees = _valeur(objet, "competences_souhaitees", defaut=[]) or []
    if isinstance(obligees, Mapping):
        obligees = [x for valeur in obligees.values()
                    for x in (valeur if isinstance(valeur, list) else [valeur])]
    if isinstance(souhaitees, Mapping):
        souhaitees = [x for valeur in souhaitees.values()
                      for x in (valeur if isinstance(valeur, list) else [valeur])]
    return {
        "exigees": [x for x in obligees if isinstance(x, str)],
        "souhaitees": [x for x in souhaitees if isinstance(x, str)],
    }


def sauvegarder_offres_collectees(
    db: Session, offres: Iterable[Any]
) -> list[Offre]:
    """Insère ou met à jour les offres selon ``(source, reference_externe)``."""
    sauvegardees: list[Offre] = []

    for offre in offres:
        source = str(_valeur(offre, "source", defaut="INCONNU")).strip()
        reference = str(
            _valeur(offre, "id_offre", "reference_externe", "hash_dedup", defaut="")
        ).strip()
        if not reference:
            raise ValueError("Chaque offre doit avoir une référence externe.")

        titre = str(_valeur(offre, "titre_poste", "titre", defaut="")).strip()
        entreprise = str(
            _valeur(offre, "nom_entreprise", "entreprise", defaut="")
        ).strip()
        url = str(
            _valeur(offre, "url_source", "url", defaut="")
        ).strip()
        if not titre or not entreprise or not url:
            raise ValueError(
                "Chaque offre doit avoir un titre, une entreprise et une URL."
            )

        competences = _competences(offre)
        valeurs = {
            "source": source,
            "reference_externe": reference,
            "titre": titre,
            "entreprise": entreprise,
            "ville": _valeur(offre, "ville"),
            "description": _valeur(offre, "description_texte", "description"),
            "competences_demandees": {
                "exigees": competences["exigees"],
                "souhaitees": competences["souhaitees"],
            },
            "formation_demandee": _valeur(offre, "formation_demandee"),
            "experience_demandee": _valeur(
                offre, "niveau_experience", "experience_demandee"
            ),
            "type_contrat": _valeur(offre, "type_contrat"),
            "mode_travail": _valeur(offre, "mode_travail"),
            "date_publication": _date(offre, "date_publication"),
            "date_limite": _date(offre, "date_limite"),
            "url": url,
        }
        date_collecte = _datetime(offre, "date_collecte")
        if date_collecte is not None:
            valeurs["date_collecte"] = date_collecte

        db.execute(
            insert(Offre)
            .values(valeurs)
            .on_conflict_do_update(
                constraint="uq_offres_source_reference",
                set_=valeurs,
            )
        )

        ligne = db.scalar(
            select(Offre).where(
                Offre.source == source,
                Offre.reference_externe == reference,
            )
        )
        sauvegardees.append(ligne)

    db.flush()
    return sauvegardees


def _trouver_offre(
    db: Session, offre_id: int | str | None, offres_persistees: Sequence[Offre]
) -> Offre | None:
    if isinstance(offre_id, int):
        return db.get(Offre, offre_id)
    if offre_id is not None:
        for offre in offres_persistees:
            if offre.reference_externe == str(offre_id):
                return offre
    return None


def sauvegarder_matchings(
    db: Session,
    profil: Profil,
    resultats: Iterable[ResultatMatching],
    offres_persistees: Sequence[Offre] | None = None,
) -> list[MatchingResultat]:
    """Met à jour les scores et détails pour un profil, sans créer de candidature."""
    lignes: list[MatchingResultat] = []
    offres_persistees = offres_persistees or []

    for resultat in resultats:
        offre = _trouver_offre(db, resultat.offre_id, offres_persistees)
        if offre is None:
            continue

        details = {
            "cosinus": resultat.cosinus,
            "competences_communes": resultat.competences_communes,
            "competences_manquantes": resultat.competences_manquantes,
            "competences_souhaitees_communes": resultat.competences_souhaitees_communes,
            "ville_correspond": resultat.ville_correspond,
        }
        stmt = (
            insert(MatchingResultat)
            .values(
                id_profil=profil.id_profil,
                id_offre=offre.id_offre,
                score_matching=float(resultat.score),
                explication_score=resultat.explication,
                details=details,
            )
            .on_conflict_do_update(
                constraint="uq_matching_resultats_profil_offre",
                set_={
                    "score_matching": float(resultat.score),
                    "explication_score": resultat.explication,
                    "details": details,
                },
            )
        )
        db.execute(stmt)
        ligne = db.scalar(
            select(MatchingResultat).where(
                MatchingResultat.id_profil == profil.id_profil,
                MatchingResultat.id_offre == offre.id_offre,
            )
        )
        lignes.append(ligne)

    db.flush()
    return lignes


def sauvegarder_candidatures(
    db: Session,
    matching_lignes: Iterable[MatchingResultat],
) -> list[Candidature]:
    """Crée une candidature uniquement pour les matchings explicitement sélectionnés.

    Applique la règle d'arrêt des postulations pour chaque utilisateur concerné
    avant toute création de nouvelle candidature.
    """
    candidatures: list[Candidature] = []
    utilisateurs_verifies: set[str] = set()

    for matching in matching_lignes:
        candidature = db.scalar(
            select(Candidature).where(Candidature.id_matching == matching.id_matching)
        )
        if candidature is None:
            profil = db.get(Profil, matching.id_profil)
            if profil is not None and profil.id_utilisateur not in utilisateurs_verifies:
                verifier_eligibilite_postulation(
                    db,
                    profil.id_utilisateur,
                    source_action="sauvegarder_candidatures",
                    id_matching=matching.id_matching,
                    id_offre=matching.id_offre,
                )
                utilisateurs_verifies.add(profil.id_utilisateur)

            candidature = Candidature(id_matching=matching.id_matching)
            db.add(candidature)
        candidatures.append(candidature)
    db.flush()
    return candidatures


def enregistrer_collecte_et_matchings(
    db: Session,
    profil: Profil,
    offres: Iterable[Any],
    resultats: Iterable[ResultatMatching],
    creer_candidatures: bool = False,
) -> dict[str, list[Any]]:
    """Pipeline E3 : sauvegarde les offres, leurs scores, puis optionnellement les candidatures."""
    offres_liste = sauvegarder_offres_collectees(db, offres)
    matchings = sauvegarder_matchings(
        db, profil, resultats, offres_persistees=offres_liste
    )
    candidatures = (
        sauvegarder_candidatures(db, matchings) if creer_candidatures else []
    )
    return {
        "offres": offres_liste,
        "matchings": matchings,
        "candidatures": candidatures,
    }
