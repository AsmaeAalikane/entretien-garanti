#!/usr/bin/env python3
"""Vérifications hors ligne de l'enveloppe du CV stocké (ParsedCVSchema + ProfilCV).

À quoi sert ce script : prouver, sans base de données ni réseau, que
- ParsedCVSchema = enveloppe technique + ``profil`` (ProfilCV), sans contenu en double ;
- le schéma et la table ``profils`` restent alignés (champs, statuts, colonnes JSONB) ;
- profil_manager remplit bien la nouvelle colonne ``profil`` ;
- le matching lit un CV stocké comme un ProfilCV ;
- le LLM ne reçoit jamais les champs de l'enveloppe.
Sans SQLAlchemy, seules les vérifications du schéma et du matching tournent.

Utilisation (depuis la racine du dépôt) :
    python docs/ia/benchmark/verifier_enveloppe.py
"""

from __future__ import annotations

import json
import re
import sys
import typing
from pathlib import Path

ICI = Path(__file__).resolve().parent
RACINE = ICI.parents[2]
sys.path.insert(0, str(RACINE / "backend"))
sys.stdout.reconfigure(errors="replace")

from pydantic import ValidationError  # noqa: E402

from app.nlp.schemas.cv_schema import CandidateProfile, ParsedCVSchema, StatutParsing  # noqa: E402
from app.schemas.cv import ProfilCV, schema_pour_llm  # noqa: E402
from app.services import matching as mt  # noqa: E402

resultats: list[tuple[str, bool]] = []
CHAMPS_ENVELOPPE = ["cv_id", "user_id", "statut_parsing", "erreur", "metadata_ingestion", "profil",
                    "texte_brut_nettoye"]
ANCIENNES_COLONNES = ["identite_contact", "resume_profil", "competences", "experiences", "formations",
                      "projets", "certifications"]
META = dict(nom_fichier_original="cv_fictif.pdf", extension_fichier=".pdf", taille_octets=1000, taille_mo=0.001,
            date_traitement="2026-11-28T10:00:00Z", moteur_extraction="pdfplumber", mode_extraction="bloc_page",
            longueur_texte_extrait=900, score_confiance_extraction=0.9)


def verifier(nom: str, condition: bool) -> None:
    resultats.append((nom, bool(condition)))
    print(f"[{'OK' if condition else 'ÉCHEC'}] {nom}")


def refuse(**donnees) -> bool:
    try:
        ParsedCVSchema(**donnees)
    except ValidationError:
        return True
    return False


def main() -> int:
    profil = ProfilCV.model_validate_json((ICI / "exemples" / "cv1_sortie_reference.json").read_text(encoding="utf-8"))
    cv = ParsedCVSchema(cv_id="CV-DEMO-1", user_id="U-DEMO-1", statut_parsing="SUCCES", metadata_ingestion=META,
                        profil=profil, texte_brut_nettoye="texte fictif")
    commun = dict(cv_id="x", user_id="u", metadata_ingestion=META, texte_brut_nettoye="")

    # 1. Le schéma : enveloppe + profil, rien en double.
    verifier("ParsedCVSchema : enveloppe (7 champs) dans le bon ordre", list(ParsedCVSchema.model_fields) == CHAMPS_ENVELOPPE)
    verifier("aucun champ de contenu en double avec ProfilCV",
             not set(ParsedCVSchema.model_fields) & set(ProfilCV.model_fields))
    verifier("profil est un ProfilCV (optionnel)",
             ProfilCV in typing.get_args(ParsedCVSchema.model_fields["profil"].annotation))
    verifier("CV fictif 1 : accepté, aller-retour JSON identique",
             ParsedCVSchema.model_validate(json.loads(cv.model_dump_json())) == cv)
    verifier("statut « ERREUR » refusé (la base attend « ECHEC »)", refuse(statut_parsing="ERREUR", profil=profil, **commun))
    verifier("SUCCES et SUCCES_AVEC_AVERTISSEMENTS sans profil : refusés",
             refuse(statut_parsing="SUCCES", **commun) and refuse(statut_parsing="SUCCES_AVEC_AVERTISSEMENTS", **commun))
    verifier("ECHEC sans profil : accepté",
             not refuse(statut_parsing="ECHEC", erreur="CV_IMAGE_NON_PARSABLE", **commun))
    profil_faux = {**profil.model_dump(), "champ_inconnu": 1}
    verifier("règles de ProfilCV gardées dans l'enveloppe (champ inconnu refusé)",
             refuse(statut_parsing="SUCCES", profil=profil_faux, **commun))
    verifier("alias CandidateProfile conservé (import du parseur)", CandidateProfile is ParsedCVSchema)
    spec = (RACINE / "docs" / "SPECIFICATIONS_PARSEUR_CV.md").read_text(encoding="utf-8")
    exemple = json.loads(spec.split("```json", 1)[1].split("```", 1)[0])
    verifier("exemple JSON de SPECIFICATIONS_PARSEUR_CV.md valide pour le schéma",
             ParsedCVSchema.model_validate(exemple).profil is not None)
    proprietes_llm = set(schema_pour_llm()["properties"])
    verifier("le LLM ne reçoit aucun champ de l'enveloppe",
             not proprietes_llm & {"cv_id", "user_id", "statut_parsing", "erreur", "metadata_ingestion",
                                   "texte_brut_nettoye", "profil"})

    # 2. Le matching lit un CV stocké comme un ProfilCV.
    reference = mt.texte_profil(profil)
    dico = cv.model_dump(mode="json")
    verifier("matching : même texte pour ProfilCV, enveloppe et son dictionnaire",
             mt.texte_profil(cv) == reference == mt.texte_profil(dico))
    verifier("matching : un CV ECHEC utilise son texte nettoyé, sans le nom",
             mt.texte_profil({**dico, "statut_parsing": "ECHEC", "profil": None,
                              "texte_brut_nettoye": "Salma Ennaji\nCompétences : Python, SQL"}) == "Compétences : Python, SQL")
    try:
        mt.texte_profil({"inconnu": 1})
        verifier("matching : dictionnaire inconnu refusé (pas de score 0 muet)", False)
    except ValidationError:
        verifier("matching : dictionnaire inconnu refusé (pas de score 0 muet)", True)

    # 3. La table profils (SQLAlchemy, sans base de données).
    try:
        from sqlalchemy.dialects import postgresql
        from sqlalchemy.schema import CreateTable
    except ImportError:
        print("\nIGNORÉ : vérifications de la table (installer SQLAlchemy).")
    else:
        from app.database.base import Base
        from app.models import Profil
        from app.services.profil_manager import CHAMPS_JSONB_PROFIL, remplacer_donnees_profil

        colonnes = [c.name for c in Profil.__table__.columns]
        verifier("table profils : colonne « profil », plus aucune des 7 anciennes colonnes",
                 "profil" in colonnes and not set(ANCIENNES_COLONNES) & set(colonnes))
        verifier("colonne profil en JSONB", isinstance(Profil.__table__.c.profil.type, postgresql.JSONB))
        contrainte = next(str(c.sqltext) for c in Profil.__table__.constraints
                          if getattr(c, "name", "") == "ck_profils_statut_parsing")
        verifier("statuts de la base = statuts du schéma",
                 set(re.findall(r"'(\w+)'", contrainte)) == set(typing.get_args(StatutParsing)))
        correspondance = {"user_id": "id_utilisateur"}
        verifier("chaque champ de l'enveloppe a sa colonne (user_id -> id_utilisateur)",
                 all(correspondance.get(c, c) in colonnes for c in CHAMPS_ENVELOPPE))
        verifier("CHAMPS_JSONB_PROFIL = colonnes JSONB du schéma",
                 set(CHAMPS_JSONB_PROFIL) == {"metadata_ingestion", "profil"} <= set(colonnes))

        class FausseSession:
            def __init__(self):
                self.requetes = []

            def execute(self, requete):
                self.requetes.append(requete)

        ligne = Profil(id_utilisateur="U-DEMO-1", cv_id="CV-DEMO-1", statut_parsing="SUCCES")
        session = FausseSession()
        remplacer_donnees_profil(session, ligne, dico)
        verifier("profil_manager : profil et métadonnées remplis, anciens matchings supprimés (1 requête)",
                 ligne.profil == dico["profil"] and ligne.metadata_ingestion == dico["metadata_ingestion"]
                 and ligne.date_mise_a_jour is not None and len(session.requetes) == 1)
        ligne.texte_brut_nettoye = "texte fictif"
        verifier("matching : une ligne Profil de la base donne le même texte que le ProfilCV",
                 mt.texte_profil(ligne) == reference)
        tables = Base.metadata.sorted_tables
        for table in tables:
            CreateTable(table).compile(dialect=postgresql.dialect())
        verifier("les 7 tables se compilent pour PostgreSQL", len(tables) == 7)

    echecs = [n for n, ok in resultats if not ok]
    print(f"\n{len(resultats) - len(echecs)}/{len(resultats)} vérifications passées (aucune base, aucun réseau).")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
