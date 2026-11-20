

---

## 1. Spécifications d'Entrée (Input)

Ce tableau définit les critères et contraintes techniques imposés à l'ingestion des fichiers de CV des candidats :

| Critère | Spécification | Détails / Contraintes |
| :--- | :--- | :--- |
| **Formats acceptés** | `.pdf`, `.docx` | PDF textuels natifs et documents Word modernes (.docx). |
| **Taille maximale** | **10 Mo** | Au-delà, rejet immédiat avec exception HTTP `413 Payload Too Large`. |
| **Encodage** | UTF-8 | Prise en charge stricte des accents (`é, è, à, ç`), apostrophes et caractères spéciaux. |
| **Moteurs d'extraction** | `pdfplumber` (PDF), `python-docx` (Word) | Extraction séquentielle avec gestion de l'agencement visuel. |
| **Contrôle qualité initial** | Détection CV scanné / image | Si texte extrait `< 50` caractères : levée de l'alerte `CV_IMAGE_NON_PARSABLE`. |
| **Nettoyage texte brut** | Pipeline Regex (`text_cleaner.py`) | Suppression des espaces multiples, sauts de ligne excessifs et puces exotiques (`•, ➢, -`). |

---

## 2. Spécifications de Sortie (Output)

Le parseur de CV extrait, normalise et retourne un objet JSON structuré composé de 8 blocs clés :

1. **Identifiants & Audit (`cv_id`, `user_id`, `statut_parsing`, `erreur`)** : Identification unique et état du traitement (`SUCCES`, `SUCCES_AVEC_AVERTISSEMENTS`, `ERREUR`).
2. **Métadonnées d'Ingestion (`metadata_ingestion`)** : Traçabilité technique (nom de fichier, taille, moteur d'extraction, langue détectée, score de confiance, avertissements regex).
3. **Identité & Coordonnées (`identite_contact`)** : Informations du candidat, mobilité géographique et liens professionnels (LinkedIn, GitHub, Portfolio) conformes aux exigences de minimisation légale.
4. **Résumé du Profil (`resume_profil`)** : Titre cible, accroche de présentation et calcul des années d'expérience cumulées.
5. **Compétences Granulaires (`competences`)** : Découpage sémantique en *hard skills*, *outils & plateformes*, *soft skills* et *langues avec niveaux certifiés/déclarés*.
6. **Parcours Professionnel (`experiences`)** : Postes occupés, entreprises, secteurs, villes, périodes d'activité, détail des missions et technologies mobilisées.
7. **Formations & Projets (`formations`, `projets`, `certifications`)** : Diplômes obtenus/en cours, projets techniques significatifs et certifications professionnelles.
8. **Texte Brut Nettoyé (`texte_brut_nettoye`)** : Corpus textuel épuré prêt à l'emploi pour le calcul d'embeddings vectoriels par le moteur de matching IA (E4).

### Format JSON de Sortie de Référence

```json
{
  "cv_id": "CV-2026-0001",
  "user_id": "USR-001",
  "statut_parsing": "SUCCES_AVEC_AVERTISSEMENTS",
  "erreur": null,
  "metadata_ingestion": {
    "nom_fichier_original": "CV_Candidat_2026.docx",
    "extension_fichier": ".docx",
    "taille_octets": 184320,
    "taille_mo": 0.18,
    "limite_taille_mo_max": 10,
    "encodage": "UTF-8",
    "date_traitement": "2026-11-20T19:58:00Z",
    "moteur_extraction": "python-docx",
    "mode_extraction": "paragraphe_par_paragraphe",
    "nettoyage_regex_applique": true,
    "longueur_texte_extrait": 1420,
    "seuil_min_caracteres": 50,
    "est_cv_image_non_parsable": false,
    "langue_detectee": "fr",
    "score_confiance_extraction": 0.92,
    "avertissements": [
      "PUCES_ET_ESPACES_NORMALISES_PAR_REGEX"
    ]
  },
  "identite_contact": {
    "nom_complet": "Youssef El Mansouri",
    "prenom": "Youssef",
    "nom": "El Mansouri",
    "email": "youssef.elmansouri@example.com",
    "telephone": "+212 6 00 00 00 00",
    "ville": "Agadir",
    "pays": "Maroc",
    "mobilite": [
      "Agadir",
      "Casablanca"
    ],
    "liens": {
      "linkedin": "https://linkedin.com/in/youssef-elmansouri",
      "github": "https://github.com/yelmansouri",
      "portfolio": null
    }
  },
  "resume_profil": {
    "titre_cible": "Data Engineer / Data Scientist Junior",
    "accroche": "Diplômé d'un Master en Data Analytics & IA, orienté pipelines de données, machine learning et déploiement cloud.",
    "annees_experience_estimees": 1.5
  },
  "competences": {
    "techniques_hard_skills": [
      "Python",
      "SQL",
      "Apache Spark",
      "Docker",
      "Git",
      "scikit-learn",
      "PyTorch"
    ],
    "outils_plateformes": [
      "PostgreSQL",
      "Linux",
      "FastAPI"
    ],
    "soft_skills": [
      "Travail en équipe",
      "Résolution de problèmes",
      "Rigueur"
    ],
    "langues": [
      {
        "langue": "Arabe",
        "niveau": "Natif"
      },
      {
        "langue": "Français",
        "niveau": "Courant"
      },
      {
        "langue": "Anglais",
        "niveau": "Professionnel"
      }
    ]
  },
  "experiences": [
    {
      "poste": "Stagiaire Data Engineer",
      "entreprise": "Atlas Data Lab",
      "secteur": "Conseil & Data",
      "ville": "Agadir",
      "date_debut": "2026-02",
      "date_fin": "2026-07",
      "en_cours": false,
      "missions": [
        "Nettoyage et structuration de jeux de données tabulaires et textuels en Python",
        "Mise en place de traitements batch et automatisation de scripts de collecte"
      ],
      "technologies_utilisees": [
        "Python",
        "pandas",
        "SQL",
        "Docker"
      ]
    }
  ],
  "formations": [
    {
      "diplome": "Master en Analyse de Données et Intelligence Artificielle (ADIA)",
      "etablissement": "Faculté des Sciences, Université Ibn Zohr",
      "ville": "Agadir",
      "date_debut": "2025-09",
      "date_fin": null,
      "en_cours": true,
      "mention": null
    }
  ],
  "projets": [
    {
      "titre": "Pipeline ETL & Modèle Prédictif",
      "contexte": "Projet académique",
      "description": "Conception d'un pipeline de traitement et d'évaluation de modèles sur des données réelles.",
      "technologies": [
        "Python",
        "scikit-learn",
        "PostgreSQL"
      ]
    }
  ],
  "certifications": [
    {
      "intitule": "Data Science & Machine Learning Fundamentals",
      "organisme": "DataCamp",
      "date_obtention": "2026-05"
    }
  ],
  "texte_brut_nettoye": "Youssef El Mansouri Agadir Maroc Expérience Stagiaire Data Engineer Atlas Data Lab Nettoyage et structuration de jeux de données"
}
```
