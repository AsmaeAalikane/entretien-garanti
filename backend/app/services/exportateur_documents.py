"""Création de fichiers PDF et Word à partir d'un document de candidature (E5)."""

from __future__ import annotations

import re
import unicodedata
from io import BytesIO
from xml.sax.saxutils import escape

from docx import Document
from docx.shared import Cm, Pt
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate


def _nom_fichier(titre: str, extension: str) -> str:
    titre_ascii = unicodedata.normalize("NFKD", titre).encode("ascii", "ignore").decode("ascii")
    nom = re.sub(r"[^A-Za-z0-9_-]+", "_", titre_ascii).strip("_-").lower()
    return f"{nom[:80] or 'candidature'}.{extension}"


def exporter_document(contenu: str, titre: str, format_document: str) -> tuple[bytes, str, str]:
    """Retourne les octets, le type MIME et le nom du fichier exporté."""
    if format_document == "pdf":
        return _exporter_pdf(contenu, titre)
    if format_document == "docx":
        return _exporter_docx(contenu, titre)
    raise ValueError("Format non pris en charge : utiliser 'pdf' ou 'docx'.")


def _paragraphes(contenu: str) -> list[str]:
    texte = contenu.replace("\r\n", "\n").replace("\r", "\n")
    return [paragraphe for paragraphe in re.split(r"\n\s*\n", texte) if paragraphe.strip()]


def _exporter_pdf(contenu: str, titre: str) -> tuple[bytes, str, str]:
    fichier = BytesIO()
    styles = getSampleStyleSheet()
    style_corps = ParagraphStyle(
        "CorpsLettre",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=11,
        leading=16,
        alignment=TA_LEFT,
        spaceAfter=12,
    )
    document = SimpleDocTemplate(
        fichier,
        pagesize=A4,
        rightMargin=2.5 * cm,
        leftMargin=2.5 * cm,
        topMargin=2.5 * cm,
        bottomMargin=2.5 * cm,
        title=titre,
    )
    contenu_pdf = [
        Paragraph(escape(paragraphe).replace("\n", "<br/>"), style_corps)
        for paragraphe in _paragraphes(contenu)
    ]
    document.build(contenu_pdf)
    return fichier.getvalue(), "application/pdf", _nom_fichier(titre, "pdf")


def _exporter_docx(contenu: str, titre: str) -> tuple[bytes, str, str]:
    document = Document()
    section = document.sections[0]
    section.top_margin = Cm(2.5)
    section.bottom_margin = Cm(2.5)
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(2.5)
    style_corps = document.styles["Normal"]
    style_corps.font.name = "Times New Roman"
    style_corps.font.size = Pt(11)

    for paragraphe in _paragraphes(contenu):
        document.add_paragraph(paragraphe)

    fichier = BytesIO()
    document.save(fichier)
    return (
        fichier.getvalue(),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        _nom_fichier(titre, "docx"),
    )
