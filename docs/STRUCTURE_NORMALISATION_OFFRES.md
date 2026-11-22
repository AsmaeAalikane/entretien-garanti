# Structure de Normalisation des Offres d'Emploi 

---

## 1. Objectif & Rôle du Schéma Pivot

Dans le cadre du pipeline de candidature automatique, les offres d'emploi sont collectées à partir de canaux hétérogènes :
* **Jeux de données de démonstration** .
* **Portails d'emploi nationaux** (*Rekrute.com*, *Emploi.ma* via scraping ou RSS).
* **Réseaux professionnels** (*LinkedIn Jobs*).

Chaque source utilise des conventions de nommage et des formats disparates. Le schéma **`NormalizedOffer`** constitue le **modèle pivot unique** : chaque offre collectée est immédiatement convertie et validée sous cette structure standardisée avant :
1. **Le stockage persistant (Base de données)** : insertion dans la table relationnelle SQL des offres.
2. **Le matching vectoriel (IA & NLP)** : comparaison des compétences et du texte de l'offre avec le profil du candidat .
3. **L'exposition API & Frontend** : restitution et filtrage sur le tableau de bord candidat.

---

## 2. Format JSON Officiel de Référence

Exemple d'une offre normalisée issue du jeu de données de démonstration :

```json
{
  "id_offre": "DEMO-MA-001",
  "hash_dedup": "sha256:9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
  "source": "Jeu de Démonstration Tech (M2 ADIA)",
  "url_source": "https://rekrute.demo.ma/offres/demo-ma-001",
  "date_publication": "2026-11-10",
  "date_collecte": "2026-11-19T16:46:00Z",
  "titre_poste": "Data Engineer Junior (Big Data & Cloud)",
  "nom_entreprise": "OCP Solutions",
  "secteur": "Industrie & Énergie",
  "ville": "Casablanca",
  "mode_travail": "non_specifie",
  "type_contrat": "CDI",
  "description_texte": "Nous recherchons un(e) Data Engineer Junior passionné(e) par les architectures de données modernes et le Big Data...",
  "competences_exigees": [
    "AWS",
    "Apache Airflow",
    "Apache Spark",
    "Databricks",
    "Docker",
    "Git",
    "PostgreSQL",
    "Python",
    "SQL",
    "dbt"
  ],
  "competences_souhaitees": [
    "Snowflake",
    "AWS Glue",
    "AWS Athena",
    "AWS S3"
  ],
  "niveau_experience": "Junior",
  "annees_experience_min": 1,
  "langues_exigees": [
    "Français",
    "Anglais"
  ]
}
```

---

## 3. Dictionnaire des Données

| Champ | Type | Description | Obligatoire ? | Valeur par défaut / Contrainte |
| :--- | :--- | :--- | :--- | :--- |
| `id_offre` | `string` | Identifiant unique pérenne de l'offre | Oui | Ex: `DEMO-MA-001`, `REK-10928` |
| `hash_dedup` | `string` | Empreinte SHA-256 (`titre` + `entreprise` + `description`) | Optionnel | Permet d'éviter les doublons lors des collectes récurrentes |
| `source` | `string` | Origine de l'annonce | Oui | Ex: `Rekrute`, `Emploi.ma`, `Jeu de Démonstration` |
| `url_source` | `string` | URL directe vers la page originale de l'offre | Optionnel | Lien cliquable pour vérification humaine |
| `date_publication` | `string` | Date de publication par le recruteur | Optionnel | Format ISO `YYYY-MM-DD` |
| `date_collecte` | `string` | Horodatage exact de l'ingestion | Oui | Format ISO-8601 UTC (ex: `2026-11-19T16:46:00Z`) |
| `titre_poste` | `string` | Intitulé normalisé du poste | Oui | Nettoyé des mentions parasites (`H/F`, `urgent`) |
| `nom_entreprise` | `string` | Nom de l'organisation recruteuse | Oui | Raison sociale épurée |
| `secteur` | `string` | Secteur économique d'activité | Optionnel | Ex: `Industrie & Énergie`, `Banque & Assurance` |
| `ville` | `string` | Ville principale du poste | Oui | Défaut: `Casablanca` (normalisé au format Titlecase) |
| `mode_travail` | `string` | Modalité de travail | Optionnel | `presentiel`, `hybride`, `teletravail`, `non_specifie` |
| `type_contrat` | `string` | Nature juridique du contrat | Oui | `CDI`, `CDD`, `Stage`, `Freelance`, `Autre` |
| `description_texte` | `string` | Corps complet de l'annonce textuelle | Oui | Balises HTML et scripts retirés |
| `competences_exigees` | `List[string]` | Hard skills et technologies indispensables | Oui | Liste de chaînes normalisées |
| `competences_souhaitees` | `List[string]` | Compétences d'ouverture ou bonus | Oui | Liste de chaînes normalisées |
| `niveau_experience` | `string` | Profil séniorité visé | Optionnel | `Junior`, `Confirmé`, `Senior` |
| `annees_experience_min` | `int` | Seuil minimal d'expérience professionnelle | Optionnel | Défaut: `0` |
| `langues_exigees` | `List[string]` | Langues de travail nécessaires | Oui | Ex: `["Français", "Anglais"]` |

---
