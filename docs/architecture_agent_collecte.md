# Chapitre Réalisation — Architecture et Implémentation du Module d'Ingestion des Offres (`AgentCollecte`)

---

## 1. Objectif et Rôle dans l'Architecture Globale

### 1.1 Contexte et Rôle E5 (Ingestion de Données)
Au sein de la plateforme **« Entretien Garanti »**, système multi-agents d'automatisation des candidatures assisté par Intelligence Artificielle, le rôle **E5 (Ingestion)** constitue le premier maillon opérationnel de la chaîne de valeur. Sans flux continu et fiabilisé d'offres d'emploi, les modules décisionnels et génératifs avals ne peuvent fonctionner.

Le module d'ingestion est incarné par la classe `AgentCollecte` (localisée dans [`backend/app/services/collecteur_offres.py`](file:///c:/Users/AbdO/Desktop/Master%202/Data%20sience/Project/Project/entretien-garanti/backend/app/services/collecteur_offres.py)). Il opère selon un paradigme **ETL (Extract, Transform, Load)** :
1. **Extract (Extraction)** : Capture des annonces d'emploi récentes sur les principaux portails de recrutement marocains (*Rekrute.com*, *Emploi.ma*) ou bascule automatique vers un jeu de données de référence local.
2. **Transform (Transformation & Normalisation)** : Homogénéisation des métadonnées hétérogènes (villes, dates, types de contrat, modalités de travail) et nettoyage textuel pour répondre aux exigences strictes de validation.
3. **Load (Chargement & Mise à disposition)** : Élimination des doublons et structuration au format pivot de l'entité UML `Offre`, prêt pour la persistance relationnelle et l'appariement algorithmique.

```mermaid
flowchart LR
    subgraph Sources["Sources Hétérogènes"]
        R[Rekrute.com]
        E[Emploi.ma]
        F[("data/offres_demo.json\n(Fallback Local)")]
    end

    subgraph E5["Rôle E5 : AgentCollecte (ETL)"]
        direction TB
        EXT["1. collecterOffres()\n(Scraping + Fallback)"]
        TRF["2. nettoyerOffres()\n(Normalisation & Filtres)"]
        DED["3. verifierDoublons()\n(Déduplication SHA-256)"]
        EXT --> TRF --> DED
    end

    subgraph Avals["Modules Avals"]
        E3[("Base PostgreSQL\n(Rôle E3 - Entité Offre)")]
        E4["Moteur de Matching IA\n(Rôle E4 - Similarité Cosinus)"]
        E1["API FastAPI\n(Rôle E1/E2 - Candidat)"]
    end

    Sources --> EXT
    DED --> E3
    E3 --> E4
    E4 --> E1
```

### 1.2 Interactions avec les Autres Rôles du Système
L'`AgentCollecte` alimente directement deux composants majeurs de l'architecture :
* **Persistance Relationnelle (Rôle E3)** : Les offres normalisées sont insérées dans la table SQL `offres` via l'ORM SQLAlchemy, assurant un stockage transactionnel indexé par référence externe et localisation.
* **Moteur de Matching IA (Rôle E4)** : Les champs textuels nettoyés (`description`, `competences_demandees`) constituent les données d'entrée des modèles de traitement automatique du langage naturel (NLP) pour évaluer l'adéquation entre le profil extrait du CV (`ProfilCV`) et les exigences du poste via des métriques vectorielles (TF-IDF / Embeddings et similarité cosinus).

---

## 2. Architecture Technique et Stratégie Hybride (Scraping + Fallback)

### 2.1 Logique d'Acquisition Multi-Sources
L'acquisition de données en environnement web réel pose d'importants défis d'ingénierie logicielle : volatilité des sélecteurs CSS, rendus côté client via JavaScript, latences réseau et barrières de sécurité périmétrique. 

Pour y répondre, `AgentCollecte` implémente une **stratégie hybride et résiliente** combinant des collecteurs HTTP synchrones et un mécanisme de repli immédiat (*fallback*).

```mermaid
flowchart TD
    Start(["Début : collecterOffres(mot_cle, ville)"]) --> T1["Tentative 1 : Scraping Rekrute.com\n(User-Agent réaliste, timeout=10s)"]
    T1 -- Succès HTTP & HTML valide --> F1["Filtrage amont des bannières & pubs\n(ex: 'Lancer 4K')"]
    T1 -- Timeout / 403 / HTML Altéré --> T2["Tentative 2 : Scraping Emploi.ma\n(User-Agent réaliste, timeout=10s)"]
    
    F1 -- Offres valides extraites --> Pool["Agrégation des offres web"]
    F1 -- Aucune offre réelle trouvée --> T2
    
    T2 -- Succès HTTP & HTML valide --> Pool
    T2 -- Timeout / 403 / HTML Altéré --> CheckPool{"Offres web > 0 ?"}
    
    Pool --> CheckPool
    CheckPool -- Oui --> Clean["Transmission à nettoyerOffres()"]
    CheckPool -- Non --> Fallback["Bascule automatique sur Fallback Local\nChargement de 'data/offres_demo.json'"]
    Fallback --> FilterDemo["Filtrage local par mot-clé & ville"]
    FilterDemo --> Clean
```

#### Configuration des Requêtes HTTP
Les requêtes d'ingestion utilisent la bibliothèque `requests` couplée à `BeautifulSoup` (parser `html.parser`). Elles sont configurées avec :
* **Un `User-Agent` représentatif** d'un navigateur moderne sous Windows afin d'éviter les rejets basiques liés aux signatures automatisées (`python-requests`) :
  ```python
  HEADERS = {
      "User-Agent": (
          "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
          "AppleWebKit/537.36 (KHTML, like Gecko) "
          "Chrome/131.0.0.0 Safari/537.36"
      ),
      "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
      "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
  }
  ```
* **Un délai d'expiration strict (`timeout=10`)** interdisant tout blocage indéfini des threads de l'application en cas de congestion du réseau distant.

### 2.2 Justification Technique et Légale du Fallback Automatique

Le basculement vers le fichier de données local [`data/offres_demo.json`](file:///c:/Users/AbdO/Desktop/Master%202/Data%20sience/Project/Project/entretien-garanti/data/offres_demo.json) répond à une triple justification :

#### 1. Justification Technique (Robustesse & Tolérance aux Pannes)
* **Protections WAF / Anti-Bot** : Certains portails comme *Emploi.ma* renvoient systématiquement des erreurs `HTTP 403 Forbidden` aux requêtes dépourvues de sessions complètes ou identifiées comme non-interactives.
* **Rendu dynamique côté client (SPA)** : Des plateformes comme *Rekrute.com* injectent du contenu asynchrone (JavaScript/React) ou des bannières promotionnelles (« Lancer 4K ») au sein des balises d'offres (`li.post-id`), rendant le parsing HTML statique partiel ou instable dans le temps.
* **Garantie de continuité de service** : En environnement de production ou de démonstration, le pipeline ne doit jamais subir d'interruption (*zero crash*). Le fallback garantit qu'un ensemble qualifié d'annonces est disponible en toute circonstance.

#### 2. Justification Légale et Éthique (Loi 09-08 & RGPD)
* **Respect des conditions de service** : Le système applique un principe de proportionnalité. En cas de blocage ou d'échec d'extraction, l'agent ne tente aucun contournement agressif de captcha ni de rotation de proxys rotatifs. Il se conforme aux directives éthiques du projet et respecte les ressources des serveurs cibles.
* **Données strictement professionnelles** : Seules les données d'annonces publiques d'entreprises sont ciblées, sans collecte de données à caractère personnel d'individus tiers, conformément aux principes de finalité de la loi marocaine 09-08 et du RGPD.

#### 3. Reproductibilité Académique et Tests (CI/CD)
Pour la soutenance de Master 2, les bancs d'essai automatisés et les pipelines d'intégration continue (CI/CD), la dépendance à des sites tiers non maîtrisés introduit un non-déterminisme inacceptable. Le dataset local fournit un référentiel stable de 15 offres étalons.

### 2.3 Séparation Stricte entre Dataset de Référence et Sorties d'Exécution

Une règle fondamentale d'architecture logicielle a été appliquée pour préserver l'intégrité des données :
* **`data/offres_demo.json` (Dataset de référence)** : Fichier immuable, versionné dans le dépôt Git. Il contient 15 offres représentatives couvrant différentes technologies, séniorités et villes marocaines. **Ce fichier n'est jamais écrasé par les exécutions de collecte**.
* **`data/offres_collectees.json` (Sortie d'exécution)** : Fichier temporaire généré lors de l'exécution directe (`__main__`), contenant les résultats filtrés et dédupliqués de la session courante. Ce fichier est consigné dans [`.gitignore`](file:///c:/Users/AbdO/Desktop/Master%202/Data%20sience/Project/Project/entretien-garanti/.gitignore#L53) pour ne pas polluer l'historique de version.

---

## 3. Pipeline de Traitement et Méthodes UML

Conformément au diagramme de classes UML du système, la classe `AgentCollecte` structure son exécution autour de trois méthodes publiques :

```mermaid
classDiagram
    class AgentCollecte {
        +collecterOffres(mot_cle: str, ville: str) : list~dict~
        +nettoyerOffres(offres: list~dict~) : list~dict~
        +verifierDoublons(offres: list~dict~) : list~dict~
        -_scraper_rekrute(mot_cle: str, ville: str) : list~dict~
        -_scraper_emploi_ma(mot_cle: str, ville: str) : list~dict~
        -_charger_fallback(mot_cle: str, ville: str) : list~dict~
    }
```

### 3.1 Méthode 1 : `collecterOffres(mot_cle: str, ville: str) -> list[dict]`
Cette méthode orchestre la collecte initiale.
1. Elle interroge successivement Rekrute.com et Emploi.ma avec les paramètres `mot_cle` (défaut : `"Data"`) et `ville` (défaut : `"Casablanca"`).
2. **Filtrage amont anti-bruit** : Dans `_scraper_rekrute`, les éléments HTML ne représentant pas de véritables postes (titres publicitaires contenant `"lancer 4k"`, URLs ne contenant pas de slug d'offre `/offre`, entreprises absentes) sont silencieusement ignorés avant toute insertion dans la liste brute.
3. **Bascule conditionnelle** : Si aucune offre valide ne ressort du scraping (blocage HTTP 403, mise en page modifiée, zéro résultat), la méthode appelle `_charger_fallback()`, charge les 15 offres de `data/offres_demo.json` et leur applique le filtre sur le mot-clé et la ville.

### 3.2 Méthode 2 : `nettoyerOffres(offres: list[dict]) -> list[dict]`
Cette méthode applique une suite déterministe de transformations et de normalisations sur chaque dictionnaire d'offre :
* **Élagage textuel (`_strip`)** : Substitution de toute séquence d'espaces multiples, tabulations ou sauts de ligne par un espace unique via l'expression régulière `re.sub(r"\s+", " ", texte).strip()`.
* **Normalisation toponymique (`_normaliser_ville`)** : Correspondance vers un ensemble contrôlé de métropoles économiques marocaines (`Casablanca`, `Rabat`, `Tanger`, `Marrakech`, `Fès`, etc.) ou conversion en `Remote` dès détection des mentions « télétravail » ou « remote ».
* **Standardisation temporelle ISO 8601 (`_normaliser_date`)** : Conversion automatique des dates textuelles en français (ex. « 15 novembre 2026 ») ou des formats `DD/MM/YYYY` vers la norme stricte `YYYY-MM-DD`.
* **Normalisation des modalités contractuelles** :
  * `type_contrat` : Cartographié vers l'énumération officielle (`CDI`, `CDD`, `Stage PFE`, `Freelance`).
  * `mode_travail` : Cartographié vers `Hybride`, `Présentiel` ou `Remote`.
* **Formatage des compétences** : Transformation garantie du champ `competences_demandees` en liste de chaînes de caractères épurées (`list[str]`).
* **Validation stricte d'intégrité** : Rejet automatique des offres où l'un des quatre champs fondamentaux (`titre`, `entreprise`, `url`, `competences_demandees`) est vide, avec traçabilité discrète en niveau `DEBUG`.

### 3.3 Méthode 3 : `verifierDoublons(offres: list[dict]) -> list[dict]`
Cette méthode implémente une déduplication en temps linéaire $\mathcal{O}(N)$ :
* **Clé de déduplication priorisée** : L'identifiant externe `reference_externe` est privilégié ; s'il est manquant, l'`url` fait office de clé de secours.
* **Génération d'empreinte SHA-256** : Pour les offres extraites du web sans identifiant natif, une référence déterministe est synthétisée par hachage de l'URL :
  $$\text{hash} = \text{SHA-256}(\text{url})[0:8] \implies \text{Ref} = \text{"REK-" + hash}$$
* **Préservation de l'ordre** : Seule la première occurrence d'une offre est conservée dans la liste finale, éliminant tout doublon sans altérer l'ordonnancement temporel initial.

---

## 4. Modèle de Données et Schéma JSON

### 4.1 Dictionnaire des 15 Attributs de l'Entité `Offre`

Chaque dictionnaire retourné par `AgentCollecte` respecte rigoureusement les 15 attributs du modèle UML du projet :

| N° | Champ | Type Python / JSON | Obligatoire | Description & Règles de Gestion |
|:---|:---|:---|:---:|:---|
| 1 | `source` | `str` | Oui | Origine de l'annonce (`"Rekrute"`, `"Emploi.ma"`, `"Demo"`) |
| 2 | `reference_externe` | `str` | Oui | Identifiant unique de l'offre (ex: `REK-2026-10001` ou hash SHA-256) |
| 3 | `titre` | `str` | Oui | Intitulé normalisé du poste (nettoyé de mentions superflues) |
| 4 | `entreprise` | `str` | Oui | Raison sociale de l'entreprise recruteuse |
| 5 | `ville` | `str` | Oui | Ville normalisée en Titlecase (`Casablanca`, `Rabat`, `Remote`...) |
| 6 | `description` | `str` | Oui | Texte descriptif complet de la mission et des responsabilités |
| 7 | `competences_demandees`| `list[str]` | Oui | Liste des compétences techniques indispensables (Hard Skills) |
| 8 | `formation_demandee` | `str` | Non | Niveau ou diplôme requis (ex: `Bac+5 en Informatique`) |
| 9 | `experience_demandee` | `str` | Non | Tranche d'expérience professionnelle (ex: `1 à 2 ans`) |
| 10 | `type_contrat` | `str` | Oui | Type juridique (`CDI`, `CDD`, `Stage PFE`, `Freelance`) |
| 11 | `mode_travail` | `str` | Oui | Organisation spatiale (`Présentiel`, `Hybride`, `Remote`) |
| 12 | `date_publication` | `str` (ISO) | Non | Date de publication par le recruteur (`YYYY-MM-DD`) |
| 13 | `date_limite` | `str` (ISO) | Non | Date limite de dépôt de candidature (`YYYY-MM-DD`) |
| 14 | `url` | `str` | Oui | Lien web vers l'annonce originale ou la fiche ressource |
| 15 | `date_collecte` | `str` (ISO-8601) | Oui | Horodatage exact de l'ingestion UTC (`YYYY-MM-DDTHH:MM:SSZ`) |

### 4.2 Exemple Concret d'Offre Normalisée
Extrait représentatif issu de [`data/offres_demo.json`](file:///c:/Users/AbdO/Desktop/Master%202/Data%20sience/Project/Project/entretien-garanti/data/offres_demo.json) :

```json
{
  "source": "Rekrute",
  "reference_externe": "REK-2026-10001",
  "titre": "Data Engineer Junior (Big Data & Cloud)",
  "entreprise": "OCP Solutions",
  "ville": "Casablanca",
  "description": "Nous recherchons un(e) Data Engineer Junior passionné(e) par les architectures de données modernes et le Big Data. Vous serez en charge de la conception et de l'optimisation des pipelines de données sur AWS, en utilisant Apache Spark, Airflow et Databricks. Vous collaborerez avec les équipes Data Science pour industrialiser les modèles ML.",
  "competences_demandees": [
    "Python",
    "SQL",
    "Apache Spark",
    "Apache Airflow",
    "AWS",
    "Docker",
    "Git",
    "PostgreSQL",
    "Databricks",
    "dbt"
  ],
  "formation_demandee": "Bac+5 en Informatique, Data Engineering ou équivalent",
  "experience_demandee": "1 à 2 ans",
  "type_contrat": "CDI",
  "mode_travail": "Hybride",
  "date_publication": "2026-11-10",
  "date_limite": "2026-12-15",
  "url": "https://www.rekrute.com/offre-data-engineer-junior-casablanca-10001.html",
  "date_collecte": "2026-11-22T16:33:00Z"
}
```

### 4.3 Passerelle vers le Schéma Pivot Pydantic `NormalizedOffer`
Pour garantir la compatibilité entre l'ingestion brute et le schéma de validation du backend, les 15 attributs de l'entité `Offre` s'alignent directement sur le schéma Pydantic [`NormalizedOffer`](file:///c:/Users/AbdO/Desktop/Master%202/Data%20sience/Project/Project/entretien-garanti/backend/app/schemas/offer_schema.py#L6-L36) :

| Attribut UML `Offre` (E5) | Champ Pydantic `NormalizedOffer` | Type Pydantic |
|:---|:---|:---|
| `reference_externe` | `id_offre` | `str` |
| `source` | `source` | `str` |
| `url` | `url_source` | `Optional[str]` |
| `titre` | `titre_poste` | `str` |
| `entreprise` | `nom_entreprise` | `str` |
| `ville` | `ville` | `str` |
| `mode_travail` | `mode_travail` | `Optional[str]` |
| `type_contrat` | `type_contrat` | `str` |
| `description` | `description_texte` | `str` |
| `competences_demandees` | `competences_exigees` | `List[str]` |
| `date_publication` | `date_publication` | `Optional[Union[date, str]]` |
| `date_collecte` | `date_collecte` | `Optional[Union[datetime, str]]` |

---

## 5. Validation Expérimentale et Résultats d'Exécution

### 5.1 Protocole de Test et Métriques Observées
Le comportement de l'agent a été validé lors de tests d'exécution avec les paramètres par défaut (`mot_cle="Data"`, `ville="Casablanca"`) :

```
Commande exécutée :
python backend/app/services/collecteur_offres.py
```

#### Journal d'Exécution Réel
```text
17:14:30 │ WARNING │ __main__ │ Emploi.ma inaccessible ou HTML modifié : 403 Client Error: Forbidden
17:14:30 │ INFO    │ __main__ │ Aucune offre valide issue du web → chargement du fallback local : offres_demo.json
17:14:30 │ INFO    │ __main__ │ Fallback local : 15 offre(s) chargée(s) depuis offres_demo.json

══════════════════════════════════════════════════════════════════════
  🔍  AGENT DE COLLECTE — Entretien Garanti (E5 Ingestion)
══════════════════════════════════════════════════════════════════════

📡  Étape 1 — Collecte des offres (scraping + fallback automatique)…
   → 6 offre(s) collectée(s)

🧹  Étape 2 — Nettoyage et normalisation des offres…
   → 6 offre(s) valide(s) après nettoyage

🔎  Étape 3 — Vérification des doublons…
   → 6 offre(s) unique(s) (0 doublon(s) retiré(s))

──────────────────────────────────────────────────────────────────────
  📊  RÉSUMÉ DES OFFRES COLLECTÉES
──────────────────────────────────────────────────────────────────────

  [01] Data Engineer Junior (Big Data & Cloud)
       🏢 OCP Solutions  │  📍 Casablanca  │  📋 CDI
       🔗 https://www.rekrute.com/offre-data-engineer-junior-casablanca-10001.ht…
       🛠️  Python, SQL, Apache Spark, Apache Airflow, AWS, Docker…

  [02] Consultant BI & Data Analyst
       🏢 CGI Maroc  │  📍 Casablanca  │  📋 CDI
       🔗 https://www.emploi.ma/offre-consultant-bi-casablanca-20002.html
       🛠️  SQL, Power BI, Tableau, Python, Excel avancé, ETL…

  [03] Freelance - Développeur Python / Data Pipelines
       🏢 DataValue Consulting  │  📍 Remote  │  📋 Freelance
       🔗 https://www.rekrute.com/offre-freelance-python-data-remote-10005.html
       🛠️  Python, Apache Airflow, dbt, BigQuery, SQL, GCP…

  [04] Chef de Projet Digital & Transformation Data
       🏢 Société Générale Maroc  │  📍 Casablanca  │  📋 CDI
       🔗 https://www.rekrute.com/offre-chef-projet-digital-casablanca-10006.htm…
       🛠️  Gestion de Projet, Agile Scrum, JIRA, Power BI, SQL, Data Governance…

  [05] Data Architect - Plateforme Data Lakehouse
       🏢 Attijariwafa Bank  │  📍 Casablanca  │  📋 CDI
       🔗 https://www.rekrute.com/offre-data-architect-lakehouse-casablanca-1000…
       🛠️  Databricks, Delta Lake, Apache Spark, Python, SQL, Data Modeling…

  [06] Product Owner Data / IA
       🏢 Majorel Maroc  │  📍 Casablanca  │  📋 CDI
       🔗 https://www.emploi.ma/offre-product-owner-data-casablanca-20006.html
       🛠️  Product Management, Agile Scrum, JIRA, SQL, Data Analytics, Stakeholder Management…

──────────────────────────────────────────────────────────────────────
  💾  Résultat de collecte sauvegardé dans : offres_collectees.json
  🔒  Dataset de référence intact : offres_demo.json
══════════════════════════════════════════════════════════════════════
  ✅  Collecte terminée : 6 offre(s) prête(s) pour le pipeline
══════════════════════════════════════════════════════════════════════
```

#### Analyse des Métriques Obtenues
1. **Résilience et déclenchement du fallback** : Face au blocage HTTP 403 d'Emploi.ma et au contenu publicitaire non-structuré de Rekrute, l'agent a basculé sur le fallback local sans lever d'exception non gérée.
2. **Précision du filtrage sémantique et géographique** : Sur les 15 offres de la base étalon, l'agent a sélectionné exactement les 6 offres correspondant aux critères croisés (« Data » dans le titre, la description ou les compétences, et « Casablanca » ou « Remote » pour la localisation).
3. **Qualité des données** : 100% des offres sélectionnées ont validé les 4 champs obligatoires lors de la phase `nettoyerOffres()`.
4. **Déduplication parfaite** : 0 doublon détecté, préservant l'intégrité de la volumétrie.

### 5.2 Articulation avec le Moteur de Matching (Rôle E4)
Une fois les offres ingérées et nettoyées, elles sont exploitées par le `MoteurMatching` de la plateforme. La compatibilité entre le profil extrait du CV candidat ($\mathbf{u}$) et chaque offre ($\mathbf{v}$) est évaluée par une fonction de score composite :

$$\text{Score}(\mathbf{u}, \mathbf{v}) = \alpha \cdot \text{Sim}_{\text{compétences}}(\mathbf{u}_{\text{comp}}, \mathbf{v}_{\text{comp}}) + \beta \cdot \text{Sim}_{\text{cosinus}}(\mathbf{u}_{\text{texte}}, \mathbf{v}_{\text{desc}})$$

Où :
* $\text{Sim}_{\text{compétences}}$ représente le taux de recouvrement strict (coefficient de Jaccard pondéré) entre les `competences_demandees` de l'offre et les compétences validées du CV (`copie.competences`).
* $\text{Sim}_{\text{cosinus}}$ mesure la proximité sémantique globale dans l'espace vectoriel :
  $$\text{Sim}_{\text{cosinus}}(\mathbf{A}, \mathbf{B}) = \frac{\mathbf{A} \cdot \mathbf{B}}{\|\mathbf{A}\|_2 \|\mathbf{B}\|_2} = \frac{\sum_{i=1}^{n} A_i B_i}{\sqrt{\sum_{i=1}^{n} A_i^2} \sqrt{\sum_{i=1}^{n} B_i^2}}$$
* $\alpha$ et $\beta$ sont les coefficients d'équilibrage fixés par la stratégie d'appariement.

La rigueur de la normalisation opérée par `AgentCollecte` (suppression du bruit, normalisation des compétences sous forme de tokens atomiques) conditionne directement la convergence et la pertinence de ce calcul de score.

---

## 6. Synthèse et Bonnes Pratiques de Génie Logiciel

Le développement de ce module d'ingestion concrétise plusieurs bonnes pratiques de génie logiciel requises pour un projet de fin d'études en Master 2 :
* **Single Responsibility Principle (SRP)** : La classe `AgentCollecte` isole rigoureusement la logique d'extraction et de normalisation des offres, découplée du stockage SQL et des calculs d'IA.
* **Architecture Défensive (Graceful Degradation)** : Le système ne s'effondre jamais face à une défaillance réseau externe ; il commute de manière déterministe vers sa source de secours.
* **Gouvernance des Données de Test** : Préservation inviolable du fichier étalon `offres_demo.json` et isolation des artefacts d'exécution dans `.gitignore`.
* **Traçabilité et Observabilité** : Journalisation à deux niveaux (`INFO` pour les jalons opérationnels essentiels, `DEBUG` pour l'analyse fine des rejets de validation).
