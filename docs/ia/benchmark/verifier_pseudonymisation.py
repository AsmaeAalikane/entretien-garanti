#!/usr/bin/env python3
"""Vérifications hors ligne de la pseudonymisation (services/pseudonymisation.py).

À quoi sert ce script : prouver, sans modèle et sans réseau, que
- le nom, l'e-mail, le téléphone et les liens des 6 CV fictifs sont masqués, et rien d'autre ;
- la réponse du LLM est restaurée sur notre machine ;
- llm_client n'envoie jamais ces valeurs, pour Ollama comme pour Gemini (faux serveurs) ;
- les contrôles anti-invention (controles_profil) donnent le même résultat qu'avant le masquage.

Utilisation (depuis la racine du dépôt) :
    python docs/ia/benchmark/verifier_pseudonymisation.py
"""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
RACINE = ICI.parents[2]
sys.path.insert(0, str(RACINE / "backend"))
sys.stdout.reconfigure(errors="replace")

from app.schemas.cv import ProfilCV  # noqa: E402
from app.services import llm_client as lc  # noqa: E402
from app.services.pseudonymisation import masquer, restaurer  # noqa: E402

resultats: list[tuple[str, bool]] = []

# Valeurs personnelles écrites dans chaque CV fictif (nom, e-mail, téléphone, lien).
PERSONNEL = {
    "cv1_etudiant_fr.txt": ["Salma", "Ennaji", "salma.ennaji@exemple.com", "+212 600 000 101", "github.com/salma"],
    "cv2_experimente_desordonne.txt": ["OMAR", "TAZILT", "omar.tazilt@exemple.com", "06 00 00 02 02"],
    "cv3_anglais.txt": ["Emily", "Doe-Sample", "emily.sample@example.com", "+212 600 000 303", "linkedin.com"],
    "cv4_presque_vide.txt": ["Rayan", "Amzil", "+212 600 000 404"],
    "cv5_piege.txt": ["Nour", "Elkassimi"],
    "cv6_en_data_engineer.txt": ["Jordan", "Testwell", "jordan.testwell@example.com", "07700 900123", "github.com"],
}
# Informations utiles au LLM, qui doivent rester visibles.
CONSERVE = {
    "cv1_etudiant_fr.txt": ["Casablanca, Maroc", "07/2025 - 09/2025", "Data Analyst", "Python"],
    "cv2_experimente_desordonne.txt": ["Marrakech", "(2010-2015)", "INGÉNIEUR DATA SENIOR", "Airflow"],
    "cv3_anglais.txt": ["Tangier, Morocco", "February 2025 - July 2025", "71% to 84%"],
    "cv4_presque_vide.txt": ["Bac+2 DUT Génie Informatique"],
    "cv5_piege.txt": ["Data Scientist", "Agadir", "2023-présent"],
    "cv6_en_data_engineer.txt": ["Leeds, United Kingdom", "2018 - 2019", "6 hours to 90 minutes"],
}


def verifier(nom: str, condition: bool) -> None:
    resultats.append((nom, bool(condition)))
    print(f"[{'OK' if condition else 'ÉCHEC'}] {nom}")


def main() -> int:
    # 1. Les 6 CV fictifs : valeurs personnelles masquées, le reste intact, retour exact.
    for nom, valeurs in PERSONNEL.items():
        texte = (ICI / "cvs_fictifs" / nom).read_text(encoding="utf-8")
        masque, table = masquer(texte)
        verifier(f"{nom} : nom, e-mail, téléphone, lien masqués",
                 not any(v.lower() in masque.lower() for v in valeurs) and "[NOM]" in masque)
        verifier(f"{nom} : dates, ville, poste et chiffres conservés", all(v in masque for v in CONSERVE[nom]))
        verifier(f"{nom} : restaurer(texte masqué) = texte d'origine", restaurer(masque, table) == texte)

    # 2. Règles de détection du nom.
    _, table = masquer("Data Scientist\nAgadir\nPython, SQL")
    verifier("en-tête « Data Scientist » : pas pris pour un nom", "[NOM]" not in table)
    _, table = masquer("CURRICULUM VITAE\nPython")
    verifier("en-tête « CURRICULUM VITAE » : pas pris pour un nom", not table)
    texte = "Jean Dupont\ncontact@exemple.com\nJean Dupont a travaillé chez Société Fictive."
    masque, table = masquer(texte)
    verifier("nom absent de l'e-mail : non détecté (prudence)", "[NOM]" not in table)
    masque, table = masquer(texte, noms_connus=["Jean Dupont"])
    verifier("noms_connus (nom du compte) : masqué partout, même hors en-tête",
             "Jean" not in masque and masque.count("[NOM]") == 2)
    masque, table = masquer("Ana Ruiz\nana.ruiz@exemple.com ; ana.ruiz@exemple.com ; ana@autre.example.com")
    verifier("e-mails : même valeur = même marque ; autre valeur = [EMAIL_2]",
             masque.count("[EMAIL]") == 2 and table.get("[EMAIL_2]") == "ana@autre.example.com")
    verifier("restaurer : listes et dictionnaires imbriqués",
             restaurer({"a": ["[NOM]", {"b": "écrire à [EMAIL]"}], "n": 3}, {"[NOM]": "X", "[EMAIL]": "y@z.example"})
             == {"a": ["X", {"b": "écrire à y@z.example"}], "n": 3})

    # 3. llm_client : rien de personnel n'est envoyé, réponse restaurée, contrôles inchangés.
    texte_cv = (ICI / "cvs_fictifs" / "cv1_etudiant_fr.txt").read_text(encoding="utf-8")
    reponse = json.dumps({
        "identite": {"nom_complet": "[NOM]", "email": "[EMAIL]", "telephone": "[TELEPHONE]",
                     "ville": "Casablanca", "pays": None, "liens": {"github": "[LIEN]"}},
        "competences": {"techniques": ["Python", "Rust"]},
        "experiences": [{"poste": "Stagiaire Data Analyst", "type_contrat": "cdi"}],
    })
    envois: list[dict] = []

    class FausseReponse:
        def __init__(self, d): self.d = json.dumps(d).encode()
        def read(self): return self.d
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def faux_urlopen(requete, timeout=None):
        corps = json.loads(requete.data.decode())
        if requete.full_url.endswith("/api/show"):
            return FausseReponse({"capabilities": ["completion"]})
        envois.append(corps)
        if "generativelanguage" in requete.full_url:
            return FausseReponse({"candidates": [{"content": {"parts": [{"text": reponse}]}}]})
        return FausseReponse({"message": {"content": reponse}})

    lc.urllib.request.urlopen = faux_urlopen
    journaux: list[str] = []

    class Capture(logging.Handler):
        def emit(self, r): journaux.append(r.getMessage())
    lc.journal.addHandler(Capture())
    lc.journal.setLevel(logging.INFO)
    secrets = PERSONNEL["cv1_etudiant_fr.txt"]

    # Variables lues seulement dans ce processus : aucune vraie clé, aucun fichier .env.
    os.environ.update({"APP_ENV": "dev", "GEMINI_API_KEY": "cle-factice-de-test"})
    par_fournisseur = {}
    for fournisseur in ("ollama", "gemini"):
        os.environ["LLM_PROVIDER"] = fournisseur
        envois.clear()
        res = lc.generer_json(None, texte_cv, ProfilCV)
        envoye = json.dumps(envois, ensure_ascii=False)
        verifier(f"{fournisseur} : ni nom, ni e-mail, ni téléphone, ni lien dans la requête",
                 bool(envois) and not any(s.lower() in envoye.lower() for s in secrets) and "[NOM]" in envoye)
        par_fournisseur[fournisseur] = res
    res = par_fournisseur["ollama"]
    ident = res.objet.identite
    verifier("réponse restaurée sur notre machine (nom, e-mail, téléphone, lien)",
             (ident.nom_complet, ident.email, ident.telephone, ident.liens.github)
             == ("Salma Ennaji", "salma.ennaji@exemple.com", "+212 600 000 101", "github.com/salma-ennaji-demo"))
    verifier("contrôles après masquage : pays rempli depuis la ligne de la ville, « Rust » retiré, contrat « cdi » remis à null",
             ident.pays == "Maroc" and res.objet.competences.techniques == ["Python"]
             and res.objet.experiences[0].type_contrat is None)
    os.environ["LLM_PROVIDER"] = "ollama"
    temoin = lc.generer_json(None, texte_cv, ProfilCV, pseudonymiser=False)
    verifier("contrôles : mêmes corrections avec et sans pseudonymisation",
             res.corrections == temoin.corrections == par_fournisseur["gemini"].corrections
             and len(res.corrections) == 3)
    verifier("pseudonymiser=False : le texte d'origine est envoyé (option explicite)",
             "salma.ennaji@exemple.com" in json.dumps(envois[-1], ensure_ascii=False))
    tout = " ".join(journaux)
    verifier("journaux : seulement un nombre de valeurs masquées, aucune valeur",
             "valeur(s) personnelle(s) masquée(s)" in tout and not any(s in tout for s in secrets))

    echecs = [n for n, ok in resultats if not ok]
    print(f"\n{len(resultats) - len(echecs)}/{len(resultats)} vérifications passées (aucun modèle, aucun réseau).")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
