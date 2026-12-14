"""Endpoints d'export des documents de candidature (E5)."""

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app.core.deps import get_current_user
from app.models import Utilisateur
from app.schemas.export_document import DemandeExportDocument
from app.services.exportateur_documents import exporter_document

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/export")
def exporter(
    demande: DemandeExportDocument,
    _utilisateur: Utilisateur = Depends(get_current_user),
) -> Response:
    """Télécharge le texte édité au format PDF ou Word."""
    contenu, type_mime, nom_fichier = exporter_document(
        demande.contenu, demande.titre, demande.format
    )
    return Response(
        content=contenu,
        media_type=type_mime,
        headers={"Content-Disposition": f'attachment; filename="{nom_fichier}"'},
    )
