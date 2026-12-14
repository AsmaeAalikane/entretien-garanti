"""Tests unitaires des contrôles déterministes anti-hallucination (E4 - Section 4)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.schemas.cv import Competences, Experience, Formation, Identite, Langue, ProfilCV, Projet
from app.schemas.documents import (
    AdaptationCV,
    CompetencesReordonnees,
    FaitUtilise,
    LettreMotivationGeneree,
    MotCleMisEnAvant,
)
from app.services.controles_documents import (
    competence_equivalente,
    resoudre_source_offre,
    resoudre_source_profil,
    valider_et_corriger_adaptation,
    valider_lettre_motivation,
)

FIXTURE_PROFIL = (
    Path(__file__).resolve().parents[1]
    / "app"
    / "services"
    / "llm_fixtures"
    / "profil_cv_test.json"
)


def _profil_complet() -> ProfilCV:
    return ProfilCV.model_validate_json(FIXTURE_PROFIL.read_text(encoding="utf-8"))


def _profil_sans_experience() -> ProfilCV:
    return ProfilCV(
        langue_cv="fr",
        identite=Identite(nom_complet="Karim Test", email="karim@test.ma", ville="Rabat"),
        titre_profil="Étudiant Licence Informatique",
        competences=Competences(
            techniques=["Python", "SQL"],
            outils=["Git"],
            transversales=["Rigueur"],
        ),
        experiences=[],
        formations=[Formation(diplome="Licence Informatique", niveau="Bac+3", etablissement="UM5")],
        projets=[
            Projet(
                nom="Projet académique Analyse",
                description="Analyse de données publiques en Python.",
                technologies=["Python"],
                date="2025-04",
            )
        ],
        langues=[Langue(langue="Français", niveau="B2")],
    )


def _offre_standard() -> dict:
    return {
        "titre_poste": "Data Analyst Junior",
        "nom_entreprise": "DataCorp Maroc",
        "ville": "Casablanca",
        "description_texte": "Nous recherchons un profil avec 3 ans d'expérience en Python, SQL et Kubernetes.",
        "competences_exigees": ["Python", "SQL", "Kubernetes"],
        "competences_souhaitees": ["Power BI"],
        "annees_experience_min": 3,
    }


def _lettre_base() -> LettreMotivationGeneree:
    return LettreMotivationGeneree(
        objet="Candidature au poste de Data Analyst Junior",
        salutation="Madame, Monsieur,",
        corps=[
            "Actuellement étudiante en Master Data Analytics & Intelligence Artificielle, je postule chez DataCorp Maroc.",
            "Lors de mon stage chez Tramelis Logistique, j'ai créé des tableaux de bord sous Power BI (réduction de 25 % du temps de reporting).",
        ],
        formule_politesse="Cordialement,",
        faits_utilises=[
            FaitUtilise(fait="Master Data Analytics & Intelligence Artificielle", origine="profil", source="formations[0].diplome"),
            FaitUtilise(fait="Réduction de 25 % du temps de préparation du reporting hebdomadaire", origine="profil", source="experiences[0].realisations[0]"),
            FaitUtilise(fait="DataCorp Maroc", origine="offre", source="nom_entreprise"),
        ],
    )


def test_resoudre_source_profil_refuse_chemins_interdits_et_hors_limites() -> None:
    profil = _profil_complet()
    assert resoudre_source_profil(profil, "competences.outils[2]") == (True, "Power BI")
    assert resoudre_source_profil(profil, "identite.email") == (False, None)
    assert resoudre_source_profil(profil, "identite.nom_complet") == (False, None)
    assert resoudre_source_profil(profil, "experiences[-1].poste") == (False, None)
    assert resoudre_source_profil(profil, "experiences[99].poste") == (False, None)
    assert resoudre_source_profil(profil, "__class__.__init__") == (False, None)
    assert resoudre_source_profil(profil, "competences..outils") == (False, None)
    assert resoudre_source_profil(profil, "champ_inconnu") == (False, None)
    assert resoudre_source_offre(_offre_standard(), "nom_entreprise") == (True, "DataCorp Maroc")
    assert resoudre_source_offre(_offre_standard(), "url_interne") == (False, None)


def test_alias_valides_et_non_equivalents() -> None:
    assert competence_equivalente("js", "JavaScript") is True
    assert competence_equivalente("sklearn", "Scikit-learn") is True
    assert competence_equivalente("PowerBI", "Power BI") is True
    assert competence_equivalente("Java", "JavaScript") is False
    assert competence_equivalente("React", "React Native") is False
    assert competence_equivalente("Python", "Kubernetes") is False


def test_adaptation_conserve_categories_valeurs_et_cardinalites_avec_doublons() -> None:
    profil = ProfilCV(
        competences=Competences(
            techniques=["Python", "SQL", "Python"],
            outils=["Git", "Docker"],
            transversales=["Rigueur"],
        )
    )
    adaptation = AdaptationCV(
        mots_cles_mis_en_avant=[MotCleMisEnAvant(mot_cle="Python", source="competences.techniques[0]")],
        competences_reordonnees=CompetencesReordonnees(
            techniques=["SQL", "Python", "Python"],
            outils=["Docker", "Git"],
            transversales=["Rigueur"],
        ),
    )
    corrigee, corrections, avertissements, erreurs = valider_et_corriger_adaptation(
        adaptation, profil, _offre_standard()
    )
    assert erreurs == []
    assert corrections == []
    assert avertissements == []
    assert corrigee.competences_reordonnees.techniques == ["SQL", "Python", "Python"]


def test_adaptation_omission_corrigee_et_ajout_ou_deplacement_rejetes() -> None:
    profil = _profil_complet()
    # Omission sûre -> réajoutée automatiquement
    adaptation_omission = AdaptationCV(
        mots_cles_mis_en_avant=[MotCleMisEnAvant(mot_cle="Python", source="competences.techniques[0]")],
        competences_reordonnees=CompetencesReordonnees(
            techniques=["SQL", "Python"],
            outils=["Power BI", "Pandas", "Scikit-learn", "Git", "Docker"],
            transversales=["Rigueur", "Travail en équipe"],
        ),
    )
    corrigee, corrections, _, erreurs = valider_et_corriger_adaptation(
        adaptation_omission, profil, _offre_standard()
    )
    assert erreurs == []
    assert set(corrigee.competences_reordonnees.techniques) == set(profil.competences.techniques)
    assert len(corrections) == 1

    # Ajout d'une compétence manquante + déplacement inter-catégorie -> erreurs sémantiques
    adaptation_invalide = AdaptationCV(
        mots_cles_mis_en_avant=[MotCleMisEnAvant(mot_cle="Kubernetes", source="competences.outils[0]")],
        competences_reordonnees=CompetencesReordonnees(
            techniques=["Python", "SQL", "Machine Learning", "Statistiques", "Docker"],
            outils=["Pandas", "Scikit-learn", "Power BI", "Git", "Kubernetes"],
            transversales=["Travail en équipe", "Rigueur"],
        ),
    )
    _, _, _, erreurs_inv = valider_et_corriger_adaptation(
        adaptation_invalide, profil, _offre_standard()
    )
    assert len(erreurs_inv) >= 2


def test_lettre_detecte_annees_experience_inventees_depuis_offre() -> None:
    profil = _profil_sans_experience()
    lettre = LettreMotivationGeneree(
        objet="Candidature Data Analyst",
        salutation="Madame, Monsieur,",
        corps=[
            "Fort de 3 ans d'expérience en Python et SQL, je souhaite rejoindre DataCorp Maroc.",
            "Je reste disponible pour un entretien.",
        ],
        formule_politesse="Cordialement,",
        faits_utilises=[
            FaitUtilise(fait="Python", origine="profil", source="competences.techniques[0]"),
            FaitUtilise(fait="DataCorp Maroc", origine="offre", source="nom_entreprise"),
        ],
    )
    _, _, _, erreurs = valider_lettre_motivation(lettre, profil, _offre_standard())
    assert any("durée d'expérience" in e.lower() for e in erreurs)


def test_lettre_detecte_projet_academique_presente_comme_experience_pro() -> None:
    profil = _profil_sans_experience()
    lettre = LettreMotivationGeneree(
        objet="Candidature",
        salutation="Bonjour,",
        corps=[
            "Lors de mon expérience professionnelle sur le Projet académique Analyse, j'ai utilisé Python.",
            "Je serais ravi de rejoindre votre équipe.",
        ],
        formule_politesse="Cordialement,",
        faits_utilises=[
            FaitUtilise(
                fait="Mon expérience professionnelle sur le Projet académique Analyse",
                origine="profil",
                source="projets[0].nom",
            ),
        ],
    )
    _, _, _, erreurs = valider_lettre_motivation(lettre, profil, _offre_standard())
    assert any("expérience professionnelle" in e for e in erreurs)


def test_lettre_detecte_source_valide_avec_affirmation_incorrecte_et_pourcentage_invente() -> None:
    profil = _profil_complet()
    lettre = _lettre_base()
    lettre.corps.append("J'ai augmenté les ventes de 80 % grâce à mes scripts.")
    lettre.faits_utilises.append(
        FaitUtilise(
            fait="5 ans d'expérience et 80 % de hausse grâce à Python",
            origine="profil",
            source="competences.techniques[0]",
        )
    )
    _, _, _, erreurs = valider_lettre_motivation(lettre, profil, _offre_standard())
    assert any("donnée chiffrée absente" in e.lower() for e in erreurs)
    assert any("pourcentage chiffré" in e.lower() for e in erreurs)


def test_lettre_detecte_competence_manquante_diplome_et_niveau_inventes() -> None:
    profil = _profil_sans_experience()
    lettre = LettreMotivationGeneree(
        objet="Candidature",
        salutation="Madame, Monsieur,",
        corps=[
            "Titulaire d'un Doctorat en informatique, je maîtrise Kubernetes et je suis bilingue en anglais.",
            "Je vous remercie de l'attention portée à ma candidature.",
        ],
        formule_politesse="Cordialement,",
        faits_utilises=[
            FaitUtilise(fait="Licence Informatique", origine="profil", source="formations[0].diplome"),
        ],
    )
    _, _, _, erreurs = valider_lettre_motivation(lettre, profil, _offre_standard())
    assert any("compétence absente du profil" in e.lower() for e in erreurs)
    assert any("diplôme" in e.lower() for e in erreurs)
    assert any("linguistique" in e.lower() for e in erreurs)


def test_fait_invente_partageant_un_mot_avec_source_valide_est_rejete() -> None:
    profil = _profil_complet()
    lettre = _lettre_base()
    # "data" est dans titre_profil ("Étudiante en Master Data Analytics & IA"), mais "Directeur Data chez Google" est faux
    lettre.faits_utilises.append(
        FaitUtilise(
            fait="Directeur Data chez Google",
            origine="profil",
            source="titre_profil",
        )
    )
    _, _, _, erreurs = valider_lettre_motivation(lettre, profil, _offre_standard())
    assert any("faits_utilises" in e for e in erreurs)


def test_pourcentage_offre_attribue_au_candidat_et_competence_souhaitee_absente() -> None:
    profil = _profil_sans_experience()
    offre = _offre_standard()
    offre["description_texte"] = "Notre entreprise vise une croissance de 40 % cette année."
    offre["competences_souhaitees"] = ["Tableau"]

    lettre = LettreMotivationGeneree(
        objet="Candidature Data Analyst Junior",
        salutation="Madame, Monsieur,",
        corps=[
            "Lors de mes projets en Python, j'ai permis une croissance de 40 % et j'ai utilisé Tableau.",
            "Je maîtrise Kubernetes et souhaite apprendre Docker pour contribuer à DataCorp Maroc.",
        ],
        formule_politesse="Cordialement,",
        faits_utilises=[
            FaitUtilise(fait="Python", origine="profil", source="competences.techniques[0]"),
            FaitUtilise(fait="DataCorp Maroc", origine="offre", source="nom_entreprise"),
        ],
    )
    _, _, _, erreurs = valider_lettre_motivation(lettre, profil, offre)
    assert any("pourcentage issu de l'offre" in e.lower() for e in erreurs)
    assert any("compétence absente du profil" in e.lower() for e in erreurs)


def test_entreprise_certification_et_competence_hors_offre_inventees() -> None:
    profil = _profil_sans_experience()
    lettre = LettreMotivationGeneree(
        objet="Candidature Data Analyst Junior",
        salutation="Madame, Monsieur,",
        corps=[
            "Lors de mon passage chez GoogleCloud, j'ai obtenu la certification AWS Solutions Architect.",
            "J'ai également développé des services critiques en Rust pour leurs équipes.",
        ],
        formule_politesse="Cordialement,",
        faits_utilises=[
            FaitUtilise(fait="DataCorp Maroc", origine="offre", source="nom_entreprise"),
        ],
    )
    _, _, _, erreurs = valider_lettre_motivation(lettre, profil, _offre_standard())
    assert any("entreprise ou organisation" in e.lower() for e in erreurs)
    assert any("certification" in e.lower() for e in erreurs)
    assert any("compétence absente du profil" in e.lower() for e in erreurs)


def test_experiences_simultanees_et_experience_sans_date_de_fin() -> None:
    # Deux expériences simultanées de 12 mois (2024-01 à 2024-12) = 1 an total, pas 2 ans !
    # + une expérience sans date de fin et en_cours=None = 0 mois ajoutés
    profil = ProfilCV(
        experiences=[
            Experience(poste="Dev A", entreprise="Ent A", date_debut="2024-01", date_fin="2024-12", en_cours=False),
            Experience(poste="Dev B", entreprise="Ent B", date_debut="2024-01", date_fin="2024-12", en_cours=False),
            Experience(poste="Dev C", entreprise="Ent C", date_debut="2020-01", date_fin=None, en_cours=None),
        ]
    )
    lettre = LettreMotivationGeneree(
        objet="Candidature",
        salutation="Madame, Monsieur,",
        corps=[
            "Fort de 2 ans d'expérience professionnelle chez Ent A et Ent B, je postule chez DataCorp Maroc.",
            "Je reste à votre disposition pour un entretien.",
        ],
        formule_politesse="Cordialement,",
        faits_utilises=[
            FaitUtilise(fait="Dev A chez Ent A", origine="profil", source="experiences[0].poste"),
        ],
    )
    _, _, _, erreurs = valider_lettre_motivation(lettre, profil, _offre_standard())
    assert any("durée d'expérience" in e.lower() for e in erreurs)


def test_niveau_linguistique_attribue_a_mauvaise_langue() -> None:
    profil = _profil_complet()  # Français C1, Arabe natif, Anglais B2
    lettre = _lettre_base()
    lettre.corps[1] = "Je suis natif en anglais et je maîtrise SQL et Python."
    _, _, _, erreurs = valider_lettre_motivation(lettre, profil, _offre_standard())
    assert any("niveau linguistique" in e.lower() for e in erreurs)


def test_adaptation_refuse_source_hors_competences_et_technologies() -> None:
    profil = _profil_complet()
    adaptation = AdaptationCV(
        mots_cles_mis_en_avant=[
            MotCleMisEnAvant(mot_cle="Fondamentaux SQL", source="certifications[0].nom"),
        ],
        competences_reordonnees=CompetencesReordonnees(
            techniques=["Python", "SQL", "Machine Learning", "Statistiques"],
            outils=["Pandas", "Scikit-learn", "Power BI", "Git", "Docker"],
            transversales=["Travail en équipe", "Rigueur"],
        ),
    )
    _, _, _, erreurs = valider_et_corriger_adaptation(adaptation, profil, _offre_standard())
    assert len(erreurs) == 1


def test_cas_valides_francais_et_anglais_sans_faux_positif() -> None:
    profil = _profil_complet()
    lettre_fr = _lettre_base()
    _, _, _, err_fr = valider_lettre_motivation(lettre_fr, profil, _offre_standard())
    assert err_fr == []

    offre_en = {
        "titre_poste": "Data Analyst Junior",
        "nom_entreprise": "DataCorp Maroc",
        "ville": "Casablanca",
        "description_texte": "Looking for a junior data analyst with Python and SQL.",
        "competences_exigees": ["Python", "SQL"],
    }
    lettre_en = LettreMotivationGeneree(
        objet="Application for Data Analyst Junior",
        salutation="Dear Hiring Manager,",
        corps=[
            "I am currently pursuing a Master Data Analytics & Intelligence Artificielle and applying to DataCorp Maroc.",
            "During my internship as Stagiaire Data Analyst at Tramelis Logistique, I used Python, Pandas and Power BI.",
        ],
        formule_politesse="Sincerely,",
        faits_utilises=[
            FaitUtilise(fait="Master Data Analytics & Intelligence Artificielle", origine="profil", source="formations[0].diplome"),
            FaitUtilise(fait="Stagiaire Data Analyst", origine="profil", source="experiences[0].poste"),
            FaitUtilise(fait="Tramelis Logistique", origine="profil", source="experiences[0].entreprise"),
            FaitUtilise(fait="DataCorp Maroc", origine="offre", source="nom_entreprise"),
        ],
    )
    _, _, _, err_en = valider_lettre_motivation(lettre_en, profil, offre_en, langue="en")
    assert err_en == []


def test_provenance_insuffisante_poste_sans_entreprise_et_faux_positifs_majuscules() -> None:
    profil = _profil_complet()
    lettre = _lettre_base()
    # "Stagiaire Data Analyst chez Tramelis Logistique" avec source="experiences[0].poste" uniquement :
    # Tramelis Logistique vient de experiences[0].entreprise -> doit être rejeté !
    lettre.faits_utilises.append(
        FaitUtilise(
            fait="Stagiaire Data Analyst chez Tramelis Logistique",
            origine="profil",
            source="experiences[0].poste",
        )
    )
    _, _, _, erreurs = valider_lettre_motivation(lettre, profil, _offre_standard(), langue="fr")
    assert any("entité nommée absente de la source déclarée" in e for e in erreurs)

    # Faux positifs majuscules sur faits en anglais / Title Case (ne doivent pas être rejetés)
    lettre_maj = _lettre_base()
    lettre_maj.faits_utilises.append(
        FaitUtilise(
            fait="Creation of Weekly Reporting Dashboards using Power BI",
            origine="profil",
            source="experiences[0].missions[1]",
        )
    )
    _, _, _, erreurs_maj = valider_lettre_motivation(lettre_maj, profil, _offre_standard(), langue="en")
    assert erreurs_maj == []


def test_lettre_francaise_avec_cv_anglais_et_traductions_legitimes() -> None:
    profil_en = ProfilCV(
        langue_cv="en",
        titre_profil="Junior Data Engineer",
        competences=Competences(
            techniques=["Python", "SQL"],
            outils=["Docker", "Git"],
            transversales=["Teamwork"],
        ),
        experiences=[
            Experience(
                poste="Data Engineering Intern",
                entreprise="CloudTech Maroc",
                date_debut="2024-06",
                date_fin="2024-09",
                en_cours=False,
                missions=["Building ETL pipelines with Python and Docker"],
                realisations=["Reduced pipeline latency by 25 percent"],
                technologies=["Python", "Docker"],
            )
        ],
        formations=[
            Formation(diplome="Master in Data Science", niveau="Bac+5", etablissement="Université Belmonde")
        ],
    )
    offre_fr = {
        "titre_poste": "Data Engineer Junior",
        "nom_entreprise": "CloudTech Maroc",
        "ville": "Rabat",
        "description_texte": "Nous recherchons un Data Engineer Junior maîtrisant Python, SQL, Docker, Apache Spark et Kafka.",
        "competences_exigees": ["Python", "SQL", "Docker", "Apache Spark", "Kafka"],
        "competences_souhaitees": ["Git", "Pandas", "Airflow"],
    }
    lettre_fr = LettreMotivationGeneree(
        objet="Candidature au poste de Data Engineer Junior",
        salutation="Madame, Monsieur,",
        corps=[
            "Actuellement diplômé d'un Master in Data Science, je souhaite rejoindre CloudTech Maroc pour le poste de Data Engineer Junior.",
            "Lors de mon stage de Data Engineering Intern chez CloudTech Maroc, j'ai réduit la latence de 25 pour cent et utilisé Python et Docker.",
        ],
        formule_politesse="Cordialement,",
        faits_utilises=[
            FaitUtilise(fait="Building ETL pipelines with Python and Docker", origine="profil", source="experiences[0].missions[0]"),
            FaitUtilise(fait="Réduction de 25 pour cent de la latence du pipeline", origine="profil", source="experiences[0].realisations[0]"),
            FaitUtilise(fait="CloudTech Maroc", origine="offre", source="nom_entreprise"),
        ],
    )
    _, _, _, erreurs = valider_lettre_motivation(lettre_fr, profil_en, offre_fr, langue="fr")
    assert erreurs == []


def test_extrapolation_generale_et_lien_causal_non_justifie_25_pourcent() -> None:
    profil = _profil_complet()
    offre = _offre_standard()

    # 1. Formulation générale laissant croire que toutes les compétences (y compris Kubernetes) sont maîtrisées
    lettre_gen = _lettre_base()
    lettre_gen.corps.append(
        "Je possède une solide maîtrise des outils d'analyse et de visualisation requis par votre offre."
    )
    _, _, _, err_gen = valider_lettre_motivation(lettre_gen, profil, offre, langue="fr")
    assert any("formulation générale" in e.lower() for e in err_gen)

    # 2. Association causale non justifiée (25 percent using Python and Pandas)
    lettre_causale_en = LettreMotivationGeneree(
        objet="Application for Data Analyst Junior",
        salutation="Dear Hiring Manager,",
        corps=[
            "I am a Master Data Analytics & Intelligence Artificielle student applying to DataCorp Maroc.",
            "During my internship at Tramelis Logistique, I achieved a 25 percent reduction in weekly reporting preparation time using Python and Pandas.",
        ],
        formule_politesse="Sincerely,",
        faits_utilises=[
            FaitUtilise(fait="Réduction de 25 % du temps de préparation du reporting hebdomadaire", origine="profil", source="experiences[0].realisations[0]"),
            FaitUtilise(fait="DataCorp Maroc", origine="offre", source="nom_entreprise"),
        ],
    )
    _, _, _, err_causale = valider_lettre_motivation(lettre_causale_en, profil, offre, langue="en")
    assert any("association causale" in e.lower() for e in err_causale)


def test_rejet_spark_kafka_airflow_et_pourcentages_multilingues() -> None:
    profil = _profil_complet()  # ne contient ni Spark, ni Kafka, ni Airflow, ni Kubernetes
    offre2 = {
        "titre_poste": "Data Engineer Junior",
        "nom_entreprise": "CloudTech Maroc",
        "ville": "Rabat",
        "description_texte": "Python, SQL, Docker, Apache Spark, Kafka, Airflow. Croissance de 40 percent.",
        "competences_exigees": ["Python", "SQL", "Docker", "Apache Spark", "Kafka"],
        "competences_souhaitees": ["Git", "Pandas", "Airflow"],
    }
    lettre = LettreMotivationGeneree(
        objet="Application for Data Engineer Junior",
        salutation="Dear Hiring Manager,",
        corps=[
            "I am experienced in Apache Spark, Kafka and Airflow for CloudTech Maroc.",
            "I also delivered a 40 percent revenue growth in my previous project.",
        ],
        formule_politesse="Sincerely,",
        faits_utilises=[
            FaitUtilise(fait="CloudTech Maroc", origine="offre", source="nom_entreprise"),
        ],
    )
    _, _, _, erreurs = valider_lettre_motivation(lettre, profil, offre2, langue="en")
    assert any("compétence absente du profil" in e.lower() for e in erreurs)
    assert any("pourcentage issu de l'offre" in e.lower() for e in erreurs)


def test_causalite_utilizing_et_variantes_fr_en() -> None:
    profil = _profil_complet()
    offre = _offre_standard()

    # Reproduction exacte de la phrase Gemini avec "utilizing"
    lettre_en = LettreMotivationGeneree(
        objet="Application for Data Analyst Junior",
        salutation="Dear Hiring Manager,",
        corps=[
            "I am a Master Data Analytics & Intelligence Artificielle student applying to DataCorp Maroc.",
            "My contributions successfully led to a reduction of 25 % in the preparation time for weekly reporting, utilizing Python, Pandas, and Power BI.",
        ],
        formule_politesse="Sincerely,",
        faits_utilises=[
            FaitUtilise(fait="Réduction de 25 % du temps de préparation du reporting hebdomadaire", origine="profil", source="experiences[0].realisations[0]"),
            FaitUtilise(fait="DataCorp Maroc", origine="offre", source="nom_entreprise"),
        ],
    )
    _, _, _, err_en = valider_lettre_motivation(lettre_en, profil, offre, langue="en")
    assert any("association causale" in e.lower() for e in err_en)

    # Variante française ("en mobilisant")
    lettre_fr = _lettre_base()
    lettre_fr.corps[1] = "J'ai obtenu une réduction de 25 % du temps de reporting en mobilisant Python et Pandas."
    _, _, _, err_fr = valider_lettre_motivation(lettre_fr, profil, offre, langue="fr")
    assert any("association causale" in e.lower() for e in err_fr)


def test_completude_provenance_competences_et_correction_source_atomique() -> None:
    profil = _profil_complet()
    offre = _offre_standard()
    # La lettre mentionne Python, SQL et Machine Learning, mais SQL et Machine Learning manquent dans faits_utilises
    # De plus, DataCorp Maroc a une source imprécise ("description_texte") -> corrigée sûrement vers "nom_entreprise"
    lettre = LettreMotivationGeneree(
        objet="Candidature Data Analyst Junior",
        salutation="Madame, Monsieur,",
        corps=[
            "Actuellement étudiante en Master Data Analytics & Intelligence Artificielle, je postule chez DataCorp Maroc.",
            "Je maîtrise Python, SQL et Machine Learning, et j'ai obtenu une réduction de 25 % du temps de reporting.",
        ],
        formule_politesse="Cordialement,",
        faits_utilises=[
            FaitUtilise(fait="Master Data Analytics & Intelligence Artificielle", origine="profil", source="formations[0].diplome"),
            FaitUtilise(fait="Python", origine="profil", source="competences.techniques[0]"),
            FaitUtilise(fait="DataCorp Maroc", origine="offre", source="description_texte"),
        ],
    )
    corrigee, corrections, _, erreurs = valider_lettre_motivation(lettre, profil, offre, langue="fr")
    assert erreurs == []
    sources = {f.source for f in corrigee.faits_utilises}
    assert "competences.techniques[1]" in sources  # SQL ajouté automatiquement
    assert "competences.techniques[2]" in sources  # Machine Learning ajouté automatiquement
    assert "experiences[0].realisations[0]" in sources  # 25 % ajouté automatiquement
    assert "nom_entreprise" in sources  # DataCorp Maroc corrigé depuis description_texte
    assert len(corrections) >= 4
