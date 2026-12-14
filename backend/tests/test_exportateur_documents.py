"""Tests de génération et de téléchargement des exports E5."""

from io import BytesIO

from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.deps import get_current_user
from app.models import Utilisateur
from app.routers.documents import router
from app.services.exportateur_documents import exporter_document


def _app_test(utilisateur: Utilisateur | None = None) -> FastAPI:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    if utilisateur is not None:
        app.dependency_overrides[get_current_user] = lambda: utilisateur
    return app


def test_export_word_preserve_le_texte_et_sanitise_le_nom() -> None:
    contenu, type_mime, nom = exporter_document(
        "Objet : Candidature\n\nBonjour,\n\nJe suis motivée.", "Lettre Élodie/2026", "docx"
    )
    document = Document(BytesIO(contenu))

    assert type_mime == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert nom == "lettre_elodie_2026.docx"
    assert [paragraphe.text for paragraphe in document.paragraphs] == [
        "Objet : Candidature",
        "Bonjour,",
        "Je suis motivée.",
    ]


def test_export_pdf_produit_un_vrai_pdf() -> None:
    contenu, type_mime, nom = exporter_document("Objet : Candidature\n\nBonjour.", "Lettre", "pdf")

    assert contenu.startswith(b"%PDF-")
    assert type_mime == "application/pdf"
    assert nom == "lettre.pdf"


def test_endpoint_exporte_et_refuse_sans_authentification() -> None:
    demande = {
        "contenu": "Objet : Candidature\n\nMadame, Monsieur,",
        "titre": "Lettre de motivation",
        "format": "pdf",
    }
    utilisateur = Utilisateur(
        id_utilisateur="USR-test",
        id_formule=1,
        nom="Candidat",
        prenom="Test",
        email="candidat@example.com",
        mot_de_passe_hache="hachage-test",
    )

    with TestClient(_app_test(utilisateur)) as client:
        reponse = client.post("/api/v1/documents/export", json=demande)
    assert reponse.status_code == 200
    assert reponse.headers["content-type"] == "application/pdf"
    assert reponse.headers["content-disposition"] == 'attachment; filename="lettre_de_motivation.pdf"'
    assert reponse.content.startswith(b"%PDF-")

    with TestClient(_app_test()) as client:
        reponse_sans_auth = client.post("/api/v1/documents/export", json=demande)
    assert reponse_sans_auth.status_code == 401


def test_endpoint_rejette_contenu_vide_ou_trop_long() -> None:
    utilisateur = Utilisateur(
        id_utilisateur="USR-test",
        id_formule=1,
        nom="Candidat",
        prenom="Test",
        email="candidat@example.com",
        mot_de_passe_hache="hachage-test",
    )
    with TestClient(_app_test(utilisateur)) as client:
        vide = client.post(
            "/api/v1/documents/export",
            json={"contenu": "  ", "titre": "Lettre", "format": "pdf"},
        )
        trop_long = client.post(
            "/api/v1/documents/export",
            json={"contenu": "x" * 50001, "titre": "Lettre", "format": "docx"},
        )

    assert vide.status_code == 422
    assert trop_long.status_code == 422
