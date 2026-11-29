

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

Le CV analysé est une **enveloppe** (`ParsedCVSchema`, `backend/app/nlp/schemas/cv_schema.py`) qui contient le profil extrait (`ProfilCV`, `backend/app/schemas/cv.py`). Le contenu du CV n'est décrit qu'à un seul endroit : `ProfilCV`.

**Enveloppe, remplie par le code (jamais par le LLM) :**

1. **Identifiants & Audit (`cv_id`, `user_id`, `statut_parsing`, `erreur`)** : identification unique et état du traitement (`SUCCES`, `SUCCES_AVEC_AVERTISSEMENTS`, `ECHEC` ; mêmes valeurs que la table `profils`). Un statut `SUCCES` ou `SUCCES_AVEC_AVERTISSEMENTS` impose un `profil`.
2. **Métadonnées d'Ingestion (`metadata_ingestion`)** : traçabilité technique (nom de fichier, taille, moteur d'extraction, langue détectée, score de confiance, avertissements regex).
3. **Texte Brut Nettoyé (`texte_brut_nettoye`)** : texte épuré, envoyé au LLM après pseudonymisation, et utilisé par le matching (E4) si le profil est absent.

**Contenu, rempli par le LLM puis vérifié par les contrôles anti-invention (`controles_profil.py`) :**

4. **Profil (`profil`)** : un `ProfilCV` (règles et champs : `docs/ia/schemas-json.md`). Il contient l'identité et les liens, le titre et le résumé, les compétences (techniques, outils, transversales), les expériences (poste, entreprise, lieu, contrat, dates, missions, réalisations, technologies), les formations (diplôme, niveau, établissement, dates, mention), les projets, les certifications, les langues (niveaux `A1` à `C2` ou `natif`) et les informations pratiques (permis, mobilité, disponibilité). Aucune donnée sensible (naissance, nationalité, famille, photo). Les années d'expérience ne sont pas stockées : le code les calcule à partir des dates.

Table correspondante : `profils` (`backend/app/models/profil.py`) : mêmes noms de champs, sauf `user_id` → `id_utilisateur` ; `metadata_ingestion` et `profil` sont en JSONB. Vérifications : `python docs/ia/benchmark/verifier_enveloppe.py`.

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
  "profil": {
    "schema_version": "1.0",
    "langue_cv": "fr",
    "identite": {
      "nom_complet": "Youssef El Mansouri",
      "email": "youssef.elmansouri@example.com",
      "telephone": "+212 6 00 00 00 00",
      "ville": "Agadir",
      "pays": "Maroc",
      "liens": {
        "linkedin": "https://linkedin.com/in/youssef-elmansouri",
        "github": "https://github.com/yelmansouri",
        "portfolio": null
      }
    },
    "titre_profil": "Data Engineer / Data Scientist Junior",
    "resume": "Diplômé d'un Master en Data Analytics & IA, orienté pipelines de données, machine learning et déploiement cloud.",
    "competences": {
      "techniques": [
        "Python",
        "SQL",
        "Apache Spark",
        "Docker",
        "Git",
        "scikit-learn",
        "PyTorch"
      ],
      "outils": [
        "PostgreSQL",
        "Linux",
        "FastAPI"
      ],
      "transversales": [
        "Travail en équipe",
        "Résolution de problèmes",
        "Rigueur"
      ]
    },
    "experiences": [
      {
        "poste": "Stagiaire Data Engineer",
        "entreprise": "Atlas Data Lab",
        "lieu": "Agadir",
        "type_contrat": "stage",
        "date_debut": "2026-02",
        "date_fin": "2026-07",
        "en_cours": false,
        "missions": [
          "Nettoyage et structuration de jeux de données tabulaires et textuels en Python",
          "Mise en place de traitements batch et automatisation de scripts de collecte"
        ],
        "realisations": [],
        "technologies": [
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
        "niveau": "Bac+5",
        "etablissement": "Faculté des Sciences, Université Ibn Zohr",
        "domaine": "Analyse de Données et Intelligence Artificielle",
        "lieu": "Agadir",
        "date_debut": "2025-09",
        "date_fin": null,
        "en_cours": true,
        "mention": null
      }
    ],
    "projets": [
      {
        "nom": "Pipeline ETL & Modèle Prédictif",
        "description": "Conception d'un pipeline de traitement et d'évaluation de modèles sur des données réelles.",
        "technologies": [
          "Python",
          "scikit-learn",
          "PostgreSQL"
        ],
        "lien": null,
        "date": null
      }
    ],
    "certifications": [
      {
        "nom": "Data Science & Machine Learning Fundamentals",
        "organisme": "DataCamp",
        "date": "2026-05"
      }
    ],
    "langues": [
      {
        "langue": "Arabe",
        "niveau": "natif"
      },
      {
        "langue": "Français",
        "niveau": "C1"
      },
      {
        "langue": "Anglais",
        "niveau": "B2"
      }
    ],
    "informations_pratiques": {
      "permis_conduire": null,
      "mobilite": "Agadir, Casablanca",
      "disponibilite": null
    },
    "centres_interet": []
  },
  "texte_brut_nettoye": "Youssef El Mansouri Agadir Maroc Expérience Stagiaire Data Engineer Atlas Data Lab Nettoyage et structuration de jeux de données"
}
```
