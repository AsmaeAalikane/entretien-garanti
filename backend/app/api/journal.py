"""Routeur FastAPI pour la consultation du journal d'activité."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import Utilisateur
from app.schemas.journal_activite import JournalActiviteListResponse, StatutJournal
from app.services.journal_service import lister_activites

router = APIRouter(prefix="/api/journal", tags=["Journal d'activité"])
router_v1 = APIRouter(prefix="/journal", tags=["Journal d'activité"])


def consulter_journal(
    utilisateur_id: str | None = Query(default=None),
    agent_module: str | None = Query(default=None),
    type_action: str | None = Query(default=None),
    statut: StatutJournal | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _current_user: Utilisateur = Depends(get_current_user),
) -> JournalActiviteListResponse:
    """Consulte l'historique des activités avec filtres et pagination."""
    resultat = lister_activites(
        db,
        utilisateur_id=utilisateur_id,
        agent_module=agent_module,
        type_action=type_action,
        statut=statut,
        limit=limit,
        offset=offset,
    )
    return JournalActiviteListResponse.model_validate(resultat)


router.add_api_route(
    "",
    consulter_journal,
    methods=["GET"],
    response_model=JournalActiviteListResponse,
    summary="Consulter le journal d'activité",
)
router_v1.add_api_route(
    "",
    consulter_journal,
    methods=["GET"],
    response_model=JournalActiviteListResponse,
    summary="Consulter le journal d'activité (v1)",
)
