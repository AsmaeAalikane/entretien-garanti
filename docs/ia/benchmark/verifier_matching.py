#!/usr/bin/env python3
"""Vérifications hors ligne du matching CV / offres (services/matching.py).

À quoi sert ce script : prouver, sans modèle de langage et sans réseau, que
- les textes comparés ne contiennent pas de données personnelles ;
- la comparaison des compétences, la ville et l'explication ne viennent que du code ;
- le classement est cohérent sur 8 offres fictives (offres_fictives.json) et les CV de test ;
- une offre vide ne plante pas, le cache évite de recalculer ;
et mesurer les durées (une mesure par cas, sur la machine qui lance le script).

Le modèle d'embedding doit déjà être dans le cache local (HF_HOME) : le script ne
télécharge rien. Sans sentence-transformers, seules les vérifications sans modèle tournent.

Utilisation (depuis la racine du dépôt) :
    python docs/ia/benchmark/verifier_matching.py
"""

from __future__ import annotations

import inspect
import json
import logging
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

ICI = Path(__file__).resolve().parent
RACINE = ICI.parents[2]
sys.path.insert(0, str(RACINE / "backend"))
sys.stdout.reconfigure(errors="replace")

from pydantic import ValidationError  # noqa: E402

from app.schemas.cv import ProfilCV  # noqa: E402
from app.schemas.matching import ResultatMatching  # noqa: E402
from app.schemas.offer_schema import NormalizedOffer  # noqa: E402
from app.services import matching as mt  # noqa: E402

resultats: list[tuple[str, bool]] = []
DOMAINES_ELOIGNES = ("comptabilite", "rh", "marketing")


def verifier(nom: str, condition: bool) -> None:
    resultats.append((nom, bool(condition)))
    print(f"[{'OK' if condition else 'ÉCHEC'}] {nom}")


def charger_offres() -> tuple[list[NormalizedOffer], dict[str, str]]:
    brut = json.loads((ICI / "offres_fictives.json").read_text(encoding="utf-8"))["offres"]
    domaines = {o["id_offre"]: o["domaine_test"] for o in brut}
    offres = [NormalizedOffer(**{k: v for k, v in o.items() if k != "domaine_test"}) for o in brut]
    return offres, domaines


def charger_profils() -> dict[str, ProfilCV | str]:
    """CV 1 en ProfilCV (sortie de référence) ; tous les CV aussi en texte brut."""
    profils: dict[str, ProfilCV | str] = {"cv1_reference": ProfilCV.model_validate_json(
        (ICI / "exemples" / "cv1_sortie_reference.json").read_text(encoding="utf-8"))}
    for fichier in sorted((ICI / "cvs_fictifs").glob("cv*.txt")):
        profils[fichier.stem] = fichier.read_text(encoding="utf-8")
    return profils


VOCABULAIRE_GABARIT = set(re.findall(r"[^\W\d_]+", inspect.getsource(mt._explication)
                                     + inspect.getsource(mt.calculer_matching)))


def ligne_base(offre: NormalizedOffer, identifiant: int) -> SimpleNamespace:
    """La même offre, comme une ligne de la table « offres » : autres noms, id entier."""
    return SimpleNamespace(id_offre=identifiant, titre=offre.titre_poste, entreprise=offre.nom_entreprise,
                           description=offre.description_texte, competences_demandees=list(offre.competences_exigees),
                           ville=offre.ville, mode_travail=offre.mode_travail)


def dict_collecteur(offre: NormalizedOffer, reference: str) -> dict:
    """La même offre, comme un dictionnaire du collecteur : noms de la base, pas d'id_offre."""
    return {"source": offre.source, "reference_externe": reference, "titre": offre.titre_poste,
            "entreprise": offre.nom_entreprise, "ville": offre.ville, "description": offre.description_texte,
            "competences_demandees": list(offre.competences_exigees),
            "mode_travail": "Remote" if offre.mode_travail == "teletravail" else "Hybride"}


def explication_sans_invention(res: ResultatMatching, offre) -> bool:
    """Vrai si l'explication = mots du gabarit + faits du résultat et de l'offre, rien d'autre."""
    texte = res.explication
    faits = [*res.competences_communes, *res.competences_manquantes, *res.competences_souhaitees_communes,
             offre.titre_poste or "", offre.ville or ""]
    for fait in sorted(faits, key=len, reverse=True):
        if fait:
            texte = texte.replace(fait, " ")
    nombres_permis = {str(res.score), "100", str(len(res.competences_communes)),
                      str(len(res.competences_communes) + len(res.competences_manquantes))}
    if not set(re.findall(r"\d+", texte)) <= nombres_permis:
        return False
    return set(re.findall(r"[^\W\d_]+", texte)) <= VOCABULAIRE_GABARIT


def verifications_sans_modele(offres, profils) -> None:
    # 1. Schéma du résultat.
    verifier("schéma : pas de champ cv_id (ajouté par E1)", "cv_id" not in ResultatMatching.model_fields)
    for mauvais in (-1, 101):
        try:
            ResultatMatching(score=mauvais, explication="x")
            verifier(f"schéma : score {mauvais} refusé", False)
        except ValidationError:
            verifier(f"schéma : score {mauvais} refusé", True)
    verifier("score_depuis_cosinus : bornes 0 et 100, entier",
             mt.score_depuis_cosinus(-1.0) == 0 and mt.score_depuis_cosinus(2.0) == 100
             and isinstance(mt.score_depuis_cosinus(0.5), int))

    # 2. Textes : aucune donnée personnelle côté profil, champs exacts côté offre.
    cv1 = profils["cv1_reference"]
    t = mt.texte_profil(cv1)
    verifier("texte_profil(ProfilCV) : ni nom, ni e-mail, ni téléphone, ni lien, ni ville",
             not any(v in t for v in ["Salma", "Ennaji", "@", "600 000", "github", "Casablanca"]))
    verifier("texte_profil(ProfilCV) : titre, compétences, poste, formation, langues présents",
             all(v in t for v in ["Master Data Analytics", "Power BI", "Stagiaire Data Analyst",
                                  "Licence", "Anglais"]))
    t = mt.texte_profil(profils["cv1_etudiant_fr"])
    verifier("texte_profil(str) : nom, e-mail, téléphone et lien retirés",
             not any(v in t for v in ["Salma", "Ennaji", "@", "600 000", "github", "[NOM]"]))
    verifier("texte_profil(str) : dates conservées (pas prises pour un téléphone)",
             "09/2022 - 06/2025" in t and "2010-2015" in mt.texte_profil(profils["cv2_experimente_desordonne"]))
    o = offres[0]
    t = mt.texte_offre(o)
    verifier("texte_offre : titre, description et compétences ; pas l'entreprise",
             o.titre_poste in t and o.description_texte in t and "Power BI" in t and "Git" in t
             and o.nom_entreprise not in t)

    # 2 bis. Offres au format de la table « offres » (base) et identifiant entier.
    verifier("texte_offre : format base (titre, description, competences_demandees) = format NormalizedOffer",
             mt.texte_offre(ligne_base(o, 12)) == mt.texte_offre(o.model_copy(update={"competences_souhaitees": []})))
    jsonb = SimpleNamespace(titre="Analyste", competences_demandees={"obligatoires": ["Python", "SQL"], "outil": "Git"})
    verifier("competences_demandees en objet JSON (JSONB) : aplaties", mt._liste(jsonb, "exigees") == ["Python", "SQL", "Git"])
    d = dict_collecteur(o, "REK-DEMO-1")
    verifier("offre en dictionnaire (collecteur) : même texte qu'en objet, identifiant = reference_externe",
             mt.texte_offre(d) == mt.texte_offre(ligne_base(o, 12)) and mt._champ(d, "identifiant") == "REK-DEMO-1")
    entier = ResultatMatching(offre_id=12, score=1, explication="x").offre_id
    texte = ResultatMatching(offre_id="DEMO-FR-001", score=1, explication="x").offre_id
    verifier("schéma : offre_id entier reste entier, texte reste texte",
             entier == 12 and isinstance(entier, int) and texte == "DEMO-FR-001")

    # 3. Compétences : normalisation par le code.
    paires = [("Scikit-learn", "sklearn"), ("Power BI", "powerbi"), ("Apache Airflow", "Airflow"),
              ("Node.js", "NodeJS"), ("Comptabilité générale", "comptabilite generale"), ("ML", "Machine Learning")]
    verifier("cle_competence : variantes simples unifiées",
             all(mt.cle_competence(a) == mt.cle_competence(b) for a, b in paires))
    verifier("cle_competence : C, C++ et C# restent distincts",
             len({mt.cle_competence(x) for x in ("C", "C++", "C#")}) == 3)
    cles = mt._cles_texte(mt.texte_profil(cv1))
    presentes, absentes = mt._repartir(["python", "SCIKIT LEARN", "Spark", "Power-BI", "python"], cles)
    verifier("compétences : présentes / absentes / doublon retiré",
             presentes == ["python", "SCIKIT LEARN", "Power-BI"] and absentes == ["Spark"])

    # 4. Profil vide : pas d'erreur, pas de modèle.
    res = mt.calculer_matching("", offres)
    verifier("profil vide : un résultat par offre, score 0, explication claire",
             len(res) == len(offres) and all(r.score == 0 and "profil" in r.explication for r in res))

    # 5. Paquet absent : erreur claire qui dit quoi installer ; import du module sans dépendance lourde.
    code = ("import sys; sys.modules['sentence_transformers'] = None; sys.path.insert(0, 'backend'); "
            "from app.services import matching as m; lourds = [x for x in ('torch', 'sentence_transformers') "
            "if sys.modules.get(x)]\ntry:\n    m.calculer_matching('Python', [type('O', (), {'titre_poste': 'x'})()])\n"
            "except m.MatchingIndisponible as e:\n    print('INSTALLER' if 'pip install sentence-transformers' "
            "in str(e) and not lourds else 'MAUVAIS')")
    sortie = subprocess.run([sys.executable, "-c", code], cwd=RACINE, capture_output=True, text=True,
                            encoding="utf-8", errors="replace").stdout
    verifier("paquet absent : MatchingIndisponible dit quoi installer ; import sans torch", "INSTALLER" in sortie)


def verifications_avec_modele(offres, domaines, profils) -> dict[str, float]:
    durees: dict[str, float] = {}
    journaux: list[str] = []

    class Capture(logging.Handler):
        def emit(self, record):
            journaux.append(record.getMessage())
    mt.journal.addHandler(Capture())
    mt.journal.setLevel(logging.INFO)

    debut = time.perf_counter()
    mt._charger_modele()
    durees["Chargement du modèle (import compris)"] = time.perf_counter() - debut

    # 6. Classement : offres data/IA avant comptabilité, RH et marketing pour les profils data.
    classements = {nom: mt.calculer_matching(p, offres) for nom, p in profils.items()}
    bonnes, paires, exceptions = 0, 0, []
    for nom in ("cv1_reference", "cv1_etudiant_fr", "cv2_experimente_desordonne", "cv3_anglais",
                "cv6_en_data_engineer"):
        verifier(f"{nom} : meilleure offre = une offre data/IA", domaines[classements[nom][0].offre_id] == "data")
        res = {r.offre_id: r.cosinus for r in classements[nom]}
        for d in (i for i in res if domaines[i] == "data"):
            for e in (i for i in res if domaines[i] in DOMAINES_ELOIGNES):
                paires += 1
                bonnes += res[d] > res[e]
                if res[d] <= res[e]:
                    exceptions.append(f"{nom} : {d} ({res[d]:.3f}) <= {e} ({res[e]:.3f})")
    verifier(f"paires (offre data, offre compta/RH/marketing) bien classées : {bonnes}/{paires} (seuil 95 %)",
             bonnes >= 0.95 * paires)
    for exception in exceptions:
        print(f"      exception connue : {exception}")

    # 7. Multilingue : un profil et une offre de langues différentes, même domaine, se rapprochent.
    res = {r.offre_id: r.cosinus for r in classements["cv1_reference"]}
    verifier("profil FR (cv1) : offres data EN plus proches que les offres FR hors data",
             min(res["DEMO-EN-001"], res["DEMO-EN-002"]) > max(res["DEMO-FR-002"], res["DEMO-FR-003"],
                                                                 res["DEMO-FR-004"]))
    for nom in ("cv3_anglais", "cv6_en_data_engineer"):
        res = {r.offre_id: r.cosinus for r in classements[nom]}
        verifier(f"profil EN ({nom}) : offre data FR plus proche que les offres EN hors data",
                 res["DEMO-FR-001"] > max(res["DEMO-EN-003"], res["DEMO-EN-004"]))

    # 8. Scores, tri, explications.
    tous = [r for c in classements.values() for r in c]
    verifier("scores entiers entre 0 et 100", all(isinstance(r.score, int) and 0 <= r.score <= 100 for r in tous))
    verifier("résultats triés par score décroissant",
             all([r.score for r in c] == sorted((r.score for r in c), reverse=True) for c in classements.values()))
    par_id = {o.id_offre: o for o in offres}
    verifier(f"explications : seulement des mots du gabarit et des faits calculés ({len(tous)} cas)",
             all(explication_sans_invention(r, par_id[r.offre_id]) for r in tous))
    r = next(r for r in classements["cv1_reference"] if r.offre_id == "DEMO-FR-001")
    verifier("cv1 / Data Analyst : 4 compétences exigées communes, 0 manquante, 2 souhaitées",
             r.competences_communes == ["Python", "SQL", "Power BI", "Pandas"]
             and r.competences_manquantes == [] and r.competences_souhaitees_communes == ["Machine Learning", "Git"])
    villes = {r.offre_id: r.ville_correspond for r in classements["cv1_reference"]}
    verifier("ville : Casablanca = vrai, Rabat = faux (profil à Casablanca)",
             villes["DEMO-FR-001"] is True and villes["DEMO-FR-002"] is False)
    verifier("ville : inconnue (null) pour un texte qui ne cite pas la ville de l'offre",
             next(r for r in classements["cv4_presque_vide"] if r.offre_id == "DEMO-FR-001").ville_correspond is None)
    verifier("compétences communes ⊂ exigées de l'offre, manquantes = exigées absentes",
             all(set(r.competences_communes) | set(r.competences_manquantes) == set(par_id[r.offre_id].competences_exigees)
                 for r in tous))

    # 9. Offres vides ou sans liste : pas d'erreur.
    vide = NormalizedOffer(id_offre="DEMO-VIDE", source="Jeu de démonstration (fictif)", titre_poste="",
                           nom_entreprise="Société Fictive", description_texte="")
    sans_liste = NormalizedOffer(id_offre="DEMO-SANS-LISTE", source="Jeu de démonstration (fictif)",
                                 titre_poste="Analyste de données", nom_entreprise="Société Fictive",
                                 description_texte="Analyse des ventes avec Python et SQL, tableaux de bord sous Power BI.")
    res = {r.offre_id: r for r in mt.calculer_matching(profils["cv1_reference"], [vide, sans_liste, object()])}
    verifier("offre vide : score 0, cosinus null, explication, aucune erreur",
             res["DEMO-VIDE"].score == 0 and res["DEMO-VIDE"].cosinus is None and "pas pu être comparée" in res["DEMO-VIDE"].explication)
    verifier("objet sans aucun champ d'offre : traité comme une offre vide", res[None].score == 0)
    r = res["DEMO-SANS-LISTE"]
    verifier("offre sans liste : compétences du profil cherchées dans la description",
             r.competences_communes == ["Python", "SQL", "Power BI"] and r.competences_manquantes == []
             and "ne liste pas de compétences" in r.explication)

    # 9 bis. Offres au format de la base : mêmes résultats, identifiants entiers conservés.
    res_base = mt.calculer_matching(profils["cv1_reference"], [ligne_base(o, i + 1) for i, o in enumerate(offres)])
    res_norm = {r.offre_id: r for r in mt.calculer_matching(
        profils["cv1_reference"], [o.model_copy(update={"competences_souhaitees": []}) for o in offres])}
    verifier("format base : 8 offres comparées (aucune à 0 par erreur), id entiers conservés",
             len(res_base) == 8 and all(isinstance(r.offre_id, int) and r.cosinus is not None for r in res_base))
    verifier("format base : mêmes scores et compétences qu'avec NormalizedOffer",
             all((r.score, r.competences_communes, r.competences_manquantes)
                 == (res_norm[offres[r.offre_id - 1].id_offre].score,
                     res_norm[offres[r.offre_id - 1].id_offre].competences_communes,
                     res_norm[offres[r.offre_id - 1].id_offre].competences_manquantes) for r in res_base))

    # 9 ter. Offres en dictionnaires (collecteur) : mêmes résultats, « Remote » = télétravail.
    res_dict = {r.offre_id: r for r in mt.calculer_matching(
        profils["cv1_reference"], [dict_collecteur(o, f"REF-{i + 1}") for i, o in enumerate(offres)])}
    verifier("dictionnaires du collecteur : mêmes scores qu'au format base, identifiants = reference_externe",
             len(res_dict) == 8 and all(res_dict[f"REF-{r.offre_id}"].score == r.score for r in res_base))
    verifier("mode « Remote » du collecteur : explication « télétravail »",
             "télétravail" in res_dict["REF-8"].explication and "télétravail" not in res_dict["REF-1"].explication)

    # 10. Cache.
    mt.vider_cache()
    avant = mt.compteurs["calculs"]
    mt.calculer_matching(profils["cv1_reference"], offres)
    premier = mt.compteurs["calculs"] - avant
    mt.calculer_matching(profils["cv1_reference"], offres)
    second = mt.compteurs["calculs"] - avant - premier
    mt.calculer_matching(profils["cv3_anglais"], offres)
    troisieme = mt.compteurs["calculs"] - avant - premier - second
    verifier(f"cache : 1er appel {premier} calculs, 2e appel 0, nouveau profil 1 seul",
             premier == len(offres) + 1 and second == 0 and troisieme == 1)

    # 11. Journaux sans donnée personnelle.
    tout = " ".join(journaux)
    verifier("journaux : ni nom, ni e-mail, ni ville, ni texte du CV",
             bool(journaux) and not any(m in tout for m in ["Salma", "Emily", "@", "Casablanca", "Python"]))

    # Mesures : une mesure par cas, cache vidé avant chaque cas.
    vingt = [o.model_copy(update={"id_offre": f"{o.id_offre}-{k}", "titre_poste": f"{o.titre_poste} (réf. {k})"})
             for k in range(3) for o in offres][:20]
    mt.vider_cache()
    debut = time.perf_counter()
    mt.calculer_matching(profils["cv1_reference"], vingt)
    durees["1 profil + 20 offres (cache vide)"] = time.perf_counter() - debut
    debut = time.perf_counter()
    mt.calculer_matching(profils["cv1_reference"], vingt)
    durees["1 profil + 20 offres (déjà en cache)"] = time.perf_counter() - debut
    return durees


def main() -> int:
    offres, domaines = charger_offres()
    profils = charger_profils()
    verifier("données : 8 offres fictives valides (4 FR, 4 EN) et 7 profils",
             len(offres) == 8 and sum(o.id_offre.startswith("DEMO-FR") for o in offres) == 4 and len(profils) == 7)
    verifications_sans_modele(offres, profils)
    try:
        import sentence_transformers  # noqa: F401
    except ImportError:
        print(f"\nIGNORÉ : vérifications avec le modèle ({mt.MESSAGE_INSTALLATION}).")
        durees = {}
    else:
        durees = verifications_avec_modele(offres, domaines, profils)

    echecs = [n for n, ok in resultats if not ok]
    print(f"\n{len(resultats) - len(echecs)}/{len(resultats)} vérifications passées "
          "(aucun modèle de langage, aucun réseau).")
    if durees:
        print(f"\nDurées sur cette machine, processeur seul, une mesure par cas (modèle : {mt.MODELE}) :")
        for cas, secondes in durees.items():
            print(f"- {cas} : {secondes:.2f} s")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
