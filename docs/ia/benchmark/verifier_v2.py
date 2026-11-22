#!/usr/bin/env python3
"""Vérifications hors ligne du prompt v2 et des contrôles côté code.

À quoi sert ce script : prouver, sans modèle et sans réseau, que
- le gabarit de cv_extraction_v2.txt suit exactement le schéma (clés et ordre) ;
- controles_profil corrige ce qu'il doit corriger, et rien d'autre ;
- llm_client applique le bon prompt et les contrôles (fausses réponses).

Utilisation (depuis la racine du dépôt) :
    python docs/ia/benchmark/verifier_v2.py
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
RACINE = ICI.parents[2]
sys.path.insert(0, str(RACINE / "backend"))
sys.path.insert(0, str(ICI))
sys.stdout.reconfigure(errors="replace")

from app.schemas.cv import ProfilCV  # noqa: E402
from app.services import llm_client as lc  # noqa: E402
from app.services.controles_profil import appliquer_controles  # noqa: E402
import verifier_schema_cv as vs  # noqa: E402

PROMPTS = RACINE / "backend" / "app" / "services" / "prompts"
resultats: list[tuple[str, bool]] = []


def verifier(nom: str, condition: bool) -> None:
    resultats.append((nom, bool(condition)))
    print(f"[{'OK' if condition else 'ÉCHEC'}] {nom}")


def profil(**donnees) -> ProfilCV:
    return ProfilCV.model_validate(donnees)


def main() -> int:
    # 1. Prompt v2 : gabarit = schéma (clés et ordre), marque présente.
    v2 = (PROMPTS / "cv_extraction_v2.txt").read_text(encoding="utf-8")
    gabarit = json.loads(v2.split("<<<GABARIT", 1)[1].split("GABARIT>>>", 1)[0])
    attendu = vs.cles_modele(ProfilCV)
    attendu.pop("schema_version")
    verifier("v2 : gabarit = schéma (mêmes clés)", vs.cles_json(gabarit) == attendu)
    verifier("v2 : gabarit = schéma (même ordre)", vs.ordre_cles(vs.cles_json(gabarit)) == vs.ordre_cles(attendu))
    verifier("v2 : marque {{TEXTE_CV}} présente", "{{TEXTE_CV}}" in v2)

    def feuilles(o):
        if isinstance(o, dict):
            return [x for v in o.values() for x in feuilles(v)]
        if isinstance(o, list):
            return [x for v in o for x in feuilles(v)] if o else [[]]
        return [o]
    verifier("v2 : gabarit avec null partout (aucune chaîne, aucun booléen)",
             all(x is None or x == [] for x in feuilles(gabarit)))
    v1 = (PROMPTS / "cv_extraction_v1.txt").read_text(encoding="utf-8")
    verifier("v2 : au moins 40 % de caractères en moins que v1", len(v2) <= 0.6 * len(v1))

    # 2. Contrôles : type de contrat.
    texte = "Analyste, Société Fictive. CDI. Stage chez Exemple SA. Contrat Fixed-term."
    p = profil(experiences=[{"type_contrat": "cdi"}, {"type_contrat": "stage"},
                            {"type_contrat": "cdd"}, {"type_contrat": "alternance"},
                            {"type_contrat": "autre"}])
    c, corr = appliquer_controles(p, texte)
    contrats = [e.type_contrat for e in c.experiences]
    verifier("contrat écrit conservé (CDI, Stage, Fixed-term)", contrats[:3] == ["cdi", "stage", "cdd"])
    verifier("contrat non écrit remis à null (alternance, autre)", contrats[3:] == [None, None])
    c2, _ = appliquer_controles(profil(experiences=[{"type_contrat": "cdi"}]), "Analyste chez Exemple SA.")
    verifier("« cdi » absent du texte → null", c2.experiences[0].type_contrat is None)

    # 3. Contrôles : niveau de langue.
    texte = "Anglais : bon niveau. Espagnol : B2. Arabe : langue maternelle. English: native."
    p = profil(langues=[{"langue": "Anglais", "niveau": "B1"}, {"langue": "Espagnol", "niveau": "B2"},
                        {"langue": "Arabe", "niveau": "natif"}])
    c, _ = appliquer_controles(p, texte)
    niveaux = [l.niveau for l in c.langues]
    verifier("niveau vague (« bon niveau » → B1) remis à null", niveaux[0] is None)
    verifier("niveau écrit (B2, langue maternelle) conservé", niveaux[1:] == ["B2", "natif"])
    c3, _ = appliquer_controles(profil(langues=[{"langue": "Français", "niveau": "natif"}]), "Français courant.")
    verifier("« natif » non écrit → null", c3.langues[0].niveau is None)

    # 4. Contrôles : niveau de diplôme (table).
    texte = "Diplôme d'ingénieur d'État. Bac+2 DUT Génie Informatique. Licence Informatique. Certificat Exemple."
    p = profil(formations=[
        {"diplome": "Diplôme d'ingénieur d'État", "niveau": "autre"},
        {"diplome": "Bac+2 DUT Génie Informatique", "niveau": "Bac+2"},
        {"diplome": "Licence Informatique", "niveau": None},
        {"diplome": "Certificat Exemple", "niveau": "Bac+5"},
        {"diplome": "MSc Exemple", "niveau": None},
    ])
    c, corr = appliquer_controles(p, texte)
    niveaux = [f.niveau for f in c.formations]
    verifier("diplôme : ingénieur → Bac+5 (recalculé)", niveaux[0] == "Bac+5")
    verifier("diplôme : « Bac+2 » écrit → conservé", niveaux[1] == "Bac+2")
    verifier("diplôme : Licence → Bac+3 ; MSc → Bac+5", niveaux[2] == "Bac+3" and niveaux[4] == "Bac+5")
    verifier("diplôme : intitulé hors table, niveau non écrit → null", niveaux[3] is None)
    verifier("diplôme : pas de correction pour le niveau écrit", "formations[1].niveau" not in [x["champ"] for x in corr])

    # 5. Contrôles : compétences, copie, champs non concernés, corrections sans données.
    texte = (RACINE / "docs/ia/benchmark/cvs_fictifs/cv5_piege.txt").read_text(encoding="utf-8")
    p = profil(identite={"nom_complet": "Nour Elkassimi", "ville": "Agadir"},
               competences={"techniques": ["Python", "Deep Learning"], "outils": ["Excel", "Spark"], "transversales": ["Rigueur"]},
               experiences=[{"poste": "Analyste données", "entreprise": "Lumeroc Assurances", "type_contrat": "cdi"}],
               langues=[{"langue": "anglais", "niveau": "B1"}])
    avant = p.model_dump_json()
    c, corr = appliquer_controles(p, texte)
    verifier("compétence absente du texte retirée (Python, Rigueur)", "Python" not in c.competences.techniques and c.competences.transversales == [])
    verifier("compétence écrite conservée (Excel ; Spark et Deep Learning sont écrits dans le texte)",
             c.competences.outils == ["Excel", "Spark"] and c.competences.techniques == ["Deep Learning"])
    verifier("profil d'origine non modifié", p.model_dump_json() == avant)
    verifier("champs non concernés inchangés", c.identite == p.identite and c.experiences[0].poste == p.experiences[0].poste)
    texte_corr = json.dumps(corr, ensure_ascii=False)
    interdits = ["Nour", "Elkassimi", "Agadir", "Lumeroc", "Python", "Rigueur", "anglais", "B1", "cdi"]
    verifier("corrections : ni texte du CV ni valeur personnelle",
             all(set(x) == {"champ", "correction"} for x in corr) and not any(m in texte_corr for m in interdits))

    # 5 bis. Contrôles : nettoyage des valeurs vides et pays.
    texte = "Inès Fictive. Ville : Lyon. Nationalité française. Projet Exemple."
    p = profil(identite={"nom_complet": "Inès Fictive", "email": "", "ville": "Lyon", "pays": "France"},
               resume=" ", centres_interet=["", "Lecture"],
               experiences=[{"poste": "Analyste", "realisations": [""], "en_cours": False}, {"en_cours": False}],
               certifications=[{"nom": None, "organisme": None, "date": None}],
               projets=[{"nom": "Projet Exemple", "lien": ""}])
    avant = p.model_dump_json()
    c, corr = appliquer_controles(p, texte)
    verifier("nettoyage : \"\" → null (e-mail, resume, lien)",
             c.identite.email is None and c.resume is None and c.projets[0].lien is None)
    verifier("nettoyage : éléments vides retirés ([\"\"], certification et expérience vides)",
             c.centres_interet == ["Lecture"] and c.experiences[0].realisations == []
             and len(c.experiences) == 1 and c.certifications == [])
    verifier("pays : « française » ne valide pas « France » → null", c.identite.pays is None)
    verifier("nettoyage et pays : profil d'origine non modifié, valeurs utiles gardées",
             p.model_dump_json() == avant and c.identite.ville == "Lyon" and c.projets[0].nom == "Projet Exemple")
    c2, _ = appliquer_controles(profil(identite={"pays": "France"}), "Lyon, France")
    verifier("pays écrit en mot entier → conservé", c2.identite.pays == "France")
    def pays_rempli(texte_cv, ville, pays=None):
        p = profil(identite={"ville": ville, "pays": pays})
        avant = p.model_dump_json()
        c, corr = appliquer_controles(p, texte_cv)
        assert p.model_dump_json() == avant, "profil d'origine modifié"
        assert not any(m in json.dumps(corr, ensure_ascii=False) for m in [ville or "Rabat", "Maroc", "France", "Kingdom"])
        return c.identite.pays
    verifier("pays manquant : « Casablanca, Maroc » → Maroc ; « Paris (France) » → France",
             pays_rempli("Inès Fictive\nCasablanca, Maroc | ines@exemple.com", "Casablanca") == "Maroc"
             and pays_rempli("Paris (France)", "Paris") == "France")
    verifier("pays manquant : « Londres, United Kingdom » → recopié sans traduction",
             pays_rempli("Londres, United Kingdom", "Londres") == "United Kingdom")
    verifier("pays : jamais pris sur une autre ligne que la ville (« Disponible en France »)",
             pays_rempli("Lyon\nDisponible en France", "Lyon") is None)
    verifier("pays : jamais depuis la nationalité, un e-mail ou sans ville",
             pays_rempli("Rabat\nnationalité marocaine", "Rabat") is None
             and pays_rempli("Rabat - nationalité : Maroc", "Rabat") is None
             and pays_rempli("Leeds | india.fictive@exemple.com", "Leeds") is None
             and pays_rempli("Maroc", None) is None)
    verifier("pays : un pays donné mais non écrit est remplacé par celui de la ligne de la ville",
             pays_rempli("Tanger, Morocco", "Tanger", "Maroc") == "Morocco")
    c3, _ = appliquer_controles(profil(titre_profil="À la recherche d'une alternance",
                                       formations=[{"mention": "Terminée"}, {"mention": "Très bien"}]), "Texte fictif.")
    c4, _ = appliquer_controles(profil(titre_profil="Développeuse web"), "Développeuse web")
    verifier("titre : phrase de recherche → null ; vrai titre conservé",
             c3.titre_profil is None and c4.titre_profil == "Développeuse web")
    verifier("mention : « Terminée » → null ; « Très bien » conservée",
             [f.mention for f in c3.formations] == [None, "Très bien"])
    verifier("corrections du nettoyage : sans valeur du CV",
             all(set(x) == {"champ", "correction"} for x in corr)
             and not any(m in json.dumps(corr, ensure_ascii=False) for m in ["Inès", "Lyon", "France", "Lecture", "Analyste"]))

    # 6. llm_client : choix du prompt et contrôles (faux Ollama, aucun réseau).
    envois = []
    reponse_ollama = json.dumps({"experiences": [{"poste": "Analyste données", "type_contrat": "cdi"}],
                                 "langues": [{"langue": "anglais", "niveau": "B1"}]})

    class FausseReponse:
        def __init__(self, d): self.d = json.dumps(d).encode()
        def read(self): return self.d
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def faux_urlopen(requete, timeout=None):
        corps = json.loads(requete.data.decode())
        envois.append(corps)
        if requete.full_url.endswith("/api/show"):
            return FausseReponse({"capabilities": ["completion"]})
        return FausseReponse({"message": {"content": reponse_ollama}, "prompt_eval_count": 10, "eval_count": 20})

    lc.urllib.request.urlopen = faux_urlopen
    journaux = []
    class Capture(logging.Handler):
        def emit(self, r): journaux.append(r.getMessage())
    lc.journal.addHandler(Capture())
    lc.journal.setLevel(logging.INFO)

    import os
    os.environ["LLM_PROVIDER"] = "ollama"
    res = lc.generer_json(None, texte, ProfilCV)
    prompt_envoye = [e for e in envois if "messages" in e][-1]["messages"][0]["content"]
    verifier("llm_client : prompt par défaut = v2", prompt_envoye.startswith("Tu recopies un CV"))
    verifier("llm_client : contrôles appliqués par défaut (contrat et niveau remis à null)",
             res.objet.experiences[0].type_contrat is None and res.objet.langues[0].niveau is None and len(res.corrections) == 2)
    res = lc.generer_json(None, texte, ProfilCV, nom_prompt="cv_extraction_v1", controles=False)
    prompt_envoye = [e for e in envois if "messages" in e][-1]["messages"][0]["content"]
    verifier("llm_client : nom_prompt=v1 → prompt v1 envoyé", prompt_envoye.startswith("Tu es un extracteur de données de CV"))
    verifier("llm_client : controles=False désactive les contrôles (aucune correction)",
             res.corrections == [] and res.objet.experiences[0].type_contrat == "cdi")
    os.environ["LLM_PROVIDER"] = "test"
    fixture = json.loads((RACINE / "backend/app/services/llm_fixtures/profil_cv_test.json").read_text(encoding="utf-8"))
    res = lc.generer_json(None, "texte fictif", ProfilCV)
    verifier("mode test : contrôles non appliqués, réponse fixe intacte",
             res.corrections == [] and json.loads(res.objet.model_dump_json(exclude={"schema_version"})) == fixture)
    tous = " ".join(journaux)
    verifier("journaux : ni texte du CV ni valeur personnelle", not any(m in tous for m in ["Nour", "Lumeroc", "Agadir", "Analyste"]))

    echecs = [n for n, ok in resultats if not ok]
    print(f"\n{len(resultats) - len(echecs)}/{len(resultats)} vérifications passées (aucun modèle, aucun réseau).")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
