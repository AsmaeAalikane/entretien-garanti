"""Service réutilisable de traçabilité et de consultation du journal d'activité."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.models.journal_activite import JournalActivite

logger = logging.getLogger(__name__)


def enregistrer_activite(
    db: Session | None = None,
    agent_module: str = "",
    type_action: str = "",
    description: str = "",
    utilisateur_id: str | None = None,
    statut: str = "SUCCES",
    metadonnees: dict[str, Any] | None = None,
    commit: bool = True,
) -> JournalActivite | None:
    """Enregistre une activité en base sans jamais bloquer le flux appelant.

    Utilise un point de sauvegarde (SAVEPOINT) lorsqu'une session appelante est fournie
    afin qu'un échec de journalisation n'annule pas la transaction métier en cours.
    """
    own_session = db is None
    session = SessionLocal() if own_session else db
    try:
        if not agent_module or not type_action or not description:
            raise ValueError(
                "Les champs agent_module, type_action et description sont obligatoires."
            )

        with session.begin_nested():
            entree = JournalActivite(
                utilisateur_id=utilisateur_id,
                agent_module=agent_module,
                type_action=type_action,
                statut=statut,
                description=description,
                metadonnees=metadonnees,
            )
            session.add(entree)
            session.flush()
            session.refresh(entree)

        if commit:
            session.commit()
            session.refresh(entree)

        if own_session:
            session.expunge(entree)
        return entree
    except Exception as exc:
        logger.warning(
            "Échec non bloquant de la journalisation (%s / %s) : %s",
            agent_module,
            type_action,
            exc,
        )
        if own_session:
            session.rollback()
        return None
    finally:
        if own_session:
            session.close()


def lister_activites(
    db: Session,
    *,
    utilisateur_id: str | None = None,
    agent_module: str | None = None,
    type_action: str | None = None,
    statut: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Liste les entrées du journal avec filtres optionnels et pagination chronologique."""
    requete = select(JournalActivite)

    if utilisateur_id is not None:
        requete = requete.where(JournalActivite.utilisateur_id == utilisateur_id)
    if agent_module is not None:
        requete = requete.where(JournalActivite.agent_module == agent_module)
    if type_action is not None:
        requete = requete.where(JournalActivite.type_action == type_action)
    if statut is not None:
        requete = requete.where(JournalActivite.statut == statut)

    total = db.scalar(select(func.count()).select_from(requete.subquery())) or 0
    items = list(
        db.scalars(
            requete.order_by(JournalActivite.cree_le.desc(), JournalActivite.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": items,
    }
