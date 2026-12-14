from docx import Document
import os


def extract_text_from_docx(docx_path: str) -> str:
    """
    Extrait l'intégralité du texte d'un document Word (.docx),
    y compris le contenu des paragraphes et des tableaux.
    """
    if not os.path.exists(docx_path):
        raise FileNotFoundError(f"Fichier DOCX introuvable : {docx_path}")

    text_parts = []
    try:
        doc = Document(docx_path)

        # 1. Extraction des paragraphes standards
        for paragraph in doc.paragraphs:
            cleaned = paragraph.text.strip()
            if cleaned:
                text_parts.append(cleaned)

        # 2. Extraction du texte situé dans les tableaux (mise en page à 2 colonnes fréquente)
        for table in doc.tables:
            for row in table.rows:
                row_texts = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                # Élimine les répétitions dues aux cellules fusionnées
                unique_row_texts = list(dict.fromkeys(row_texts))
                if unique_row_texts:
                    text_parts.append(" | ".join(unique_row_texts))

    except Exception as e:
        raise RuntimeError(f"Erreur lors de la lecture du fichier DOCX ({docx_path}) : {str(e)}")

    return "\n".join(text_parts)
