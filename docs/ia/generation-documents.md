# Génération de lettres personnalisées et adaptation des mots-clés du CV (E4 — Section 4)

Ce document décrit le service IA de génération de documents de candidature du projet **« Entretien Garanti »**, implémenté pour la **Section 4 (tâche E4)**.

---

## 1. Architecture du service

Le service est **indépendant de FastAPI, de la base de données et des quotas**. Il repose sur quatre briques :

1. **Schémas stricts** : [`backend/app/schemas/documents.py`](../../backend/app/schemas/documents.py)
2. **Prompts versionnés** :
   - [`backend/app/services/prompts/lettre_v1.txt`](../../backend/app/services/prompts/lettre_v1.txt)
   - [`backend/app/services/prompts/adaptation_cv_v1.txt`](../../backend/app/services/prompts/adaptation_cv_v1.txt)
3. **Client LLM unique** : [`backend/app/services/llm_client.py`](../../backend/app/services/llm_client.py) (remplacement de placeholders en une seule passe, température paramétrable, modes `ollama`, `gemini`, `test`).
4. **Contrôles anti-hallucination déterministes** : [`backend/app/services/controles_documents.py`](../../backend/app/services/controles_documents.py)
5. **Orchestrateur** : [`backend/app/services/generation_documents.py`](../../backend/app/services/generation_documents.py)

---

## 2. Les deux prompts et leurs rôles

| Prompt | Rôle | Température | Variables injectées |
|---|---|---|---|
| `lettre_v1.txt` | Rédige une lettre structurée (`objet`, `salutation`, `corps`, `formule_politesse`) avec traçabilité explicite `faits_utilises` (`origine`: `"profil"` ou `"offre"`, `source`). | `0.25` par défaut (`0.0` à `0.3` max) | `{{LANGUE_LETTRE}}`, `{{PROFIL_JSON}}`, `{{OFFRE_JSON}}`, `{{COMPETENCES_COMMUNES}}`, `{{COMPETENCES_MANQUANTES}}` |
| `adaptation_cv_v1.txt` | Sélectionne les mots-clés pertinents (`mots_cles_mis_en_avant` avec `source`) et réordonne chaque catégorie de `ProfilCV.competences` sans ajout, suppression ni déplacement inter-catégories. | `0.0` | `{{PROFIL_JSON}}`, `{{OFFRE_JSON}}`, `{{COMPETENCES_COMMUNES}}`, `{{COMPETENCES_MANQUANTES}}` |

Les deux prompts contiennent une consigne anti-injection explicite traitant les blocs `PROFIL`, `OFFRE` et `MATCHING` uniquement comme des données.

---

## 3. Schémas d'entrée et de sortie

### Entrées acceptées
- **`profil`** : `ProfilCV`, `ParsedCVSchema`, modèle ORM `Profil` ou `dict` équivalent (jamais modifié en place).
- **`offre`** : `NormalizedOffer`, modèle ORM `Offre` ou `dict` équivalent.
- **`matching`** *(optionnel)* : `ResultatMatching`, `MatchingResultat` ou `dict`. S'il est absent, obsolète ou incohérent avec le profil actuel, les compétences communes et manquantes sont recalculées de manière déterministe depuis le `ProfilCV` et l'offre.

### Sorties (`ResultatGenerationDocument`)
- **`LettreMotivationGeneree`** (`extra="forbid"`) : `objet`, `salutation`, `corps`, `formule_politesse`, `faits_utilises` (`list[FaitUtilise]` avec `fait`, `origine: "profil" | "offre"`, `source`).
- **`AdaptationCV`** (`extra="forbid"`) :
  - `mots_cles_mis_en_avant` : `list[MotCleMisEnAvant]` (`mot_cle`, `source`).
  - `competences_reordonnees` : `CompetencesReordonnees` (`techniques`, `outils`, `transversales`), conservant exactement les valeurs et cardinalités d'origine de chaque catégorie.
- **`ResultatGenerationDocument`** :
  - `type_document` (`"lettre_motivation"` | `"adaptation_cv"`)
  - `contenu` (`LettreMotivationGeneree` | `AdaptationCV`)
  - `texte_final` (`str` assemblé pour la lettre, `None` pour l'adaptation)
  - `valide` (`bool`)
  - `avertissements` (`list[str]`)
  - `corrections` (`list[dict[str, str]]`, sans PII)
  - `metadonnees_llm` (`MetadonneesLLM` : fournisseur, modèle, latence (`duree_ms` et `duree_s`), tentatives, requêtes HTTP, tokens, `cache_hits`, `cache_misses` et `cout_estime_usd`).

---

## 4. Signatures des fonctions publiques et exemples

```python
from app.services.generation_documents import (
    adapter_mots_cles_cv,
    generer_lettre_motivation,
)

# 1. Lettre de motivation personnalisée
res_lettre = generer_lettre_motivation(
    profil,
    offre,
    langue="fr",        # "fr" ou "en"
    matching=matching,  # optionnel
    temperature=0.25,   # bornée dans [0.0, 0.3]
    diagnostic=False,   # True (uniquement si APP_ENV in ("dev", "demo")) expose details_diagnostic sur ErreurHallucinationDocument
)
print(res_lettre.texte_final)

# 2. Adaptation des mots-clés du CV
res_adapt = adapter_mots_cles_cv(
    profil,
    offre,
    matching=matching,  # optionnel
)
print(res_adapt.contenu.competences_reordonnees)
```

---

## 5. Exceptions possibles

- `ValueError` : paramètres invalides (`temperature > 0.3`, langue hors `("fr", "en")`, profil ou offre incomplets).
- `ErreurHallucinationDocument` (`controles_documents.py`) : génération rejetée après échec des contrôles déterministes et de la tentative de correction sémantique (attribut `.raisons`).
- `ErreurLLM` (`llm_client.py`) :
  - `ErreurConfiguration` : variable d'environnement manquante/invalide ou prompt introuvable.
  - `ErreurModeInterdit` : `gemini` utilisé hors `APP_ENV in ("dev", "demo")`.
  - `ErreurDelai` : dépassement de `LLM_TIMEOUT_S`.
  - `ErreurFournisseur` : fournisseur injoignable ou erreur HTTP (ex. 503 après 2 réessais Gemini).
  - `ErreurSortieInvalide` : JSON/Pydantic toujours invalide après 1 nouvelle tentative.

---

## 6. Contrôles anti-hallucination, garanties et limites réelles

### Contrôles implémentés (E4)
1. **Résolution sûre des chemins `source`** : parseur strict par liste blanche (`_CHAMPS_PROFIL_RACINE`, `_SOUS_CHAMPS_PROFIL`, `_CHAMPS_OFFRE_AUTORISES`), sans `eval`, refusant `identite.*`, indices négatifs, hors limites et champs internes.
2. **Stratégie de provenance des faits (`faits_utilises`)** :
   - Chaque entrée doit être **atomique** (1 champ = 1 source exacte) et citer la valeur dans sa langue d'origine sans l'enrichir ni combiner plusieurs champs sous une seule source.
   - Les entités nommées citées dans `fait` sont vérifiées **contre la source déclarée elle-même** (ex. `experiences[0].poste` ne suffit pas à justifier le nom d'entreprise issu de `experiences[0].entreprise`).
   - **Correction sûre et complétion déterministe** : si un `fait` atomique correspond exactement à un champ unique du profil ou de l'offre mais que sa `source` était imprécise, la source exacte est restaurée et tracée dans `corrections`. De même, si une compétence technique/outil ou une réalisation chiffrée du profil est citée dans la lettre sans entrée dédiée dans `faits_utilises`, sa référence exacte est ajoutée automatiquement sans jamais inventer de source.
3. **Stratégie de validation multilingue** :
   - `valider_lettre_motivation(..., langue=...)` compare la langue demandée à `profil.langue_cv`.
   - En contexte monolingue, la fidélité lexicale est stricte ; en contexte multilingue (ex. CV français → lettre anglaise), la citation originale ou un ancrage vérifiable (terme technique, chiffre ou entité) est exigé sans pénaliser les traductions légitimes ni les majuscules de mots courants.
   - L'assemblage texte utilise `Objet :` en français et `Subject:` en anglais.
4. **Conservation stricte des catégories du CV** : vérification par `collections.Counter` de chaque catégorie (`techniques`, `outils`, `transversales`) avec conservation exacte des valeurs et doublons d'origine.
5. **Vérification des alias** : table fermée d'équivalences exactes (`_GROUPES_ALIAS_SURS`), sans élargissement sémantique abusif.
6. **Vérification des lettres et extrapolations** :
   - détection des années d'expérience inventées (calcul conservateur avec fusion des chevauchements) ;
   - détection de projets académiques (`projets`) présentés comme expériences professionnelles ;
   - détection des compétences manquantes (exigées et souhaitées) ou hors offre revendiquées comme acquises, y compris via des formulations générales (*« maîtrise des outils requis par votre offre »*, *« all required skills »*) ;
   - détection des pourcentages (`%`, `percent`, `pour cent`) inventés ou issus de l'offre attribués au candidat, ainsi que des **associations causales non justifiées** entre un résultat chiffré et une technologie (connecteurs FR/EN tels que *« grâce à »*, *« en mobilisant »*, *« using »*, *« utilizing »*, *« leveraging »*, *« powered by »*...) lorsque cette technologie n'est pas liée au chiffre dans le profil.
   - détection des entreprises, certifications, diplômes et niveaux linguistiques (vérifiés **par langue**) absents du profil.
7. **Diagnostic sécurisé des rejets** : en cas d'échec, `ErreurHallucinationDocument.raisons` et les journaux `WARNING` exposent uniquement des motifs structurels sans PII ni contenu brut de CV ou de lettre. En environnement `dev` ou `demo` uniquement (`APP_ENV`), `diagnostic=True` renseigne `ErreurHallucinationDocument.details_diagnostic` (index, origine, source, fait et motif) pour faciliter le débogage sur données fictives.

### Garanties déterministes et limites réelles
- **Garanties déterministes** :
  - conformité structurelle JSON/Pydantic (`extra="forbid"`, entre 2 et 4 paragraphes non vides) ;
  - conservation exacte des 3 catégories, valeurs et cardinalités (doublons inclus) de `competences_reordonnees` ;
  - validité des chemins `source` par liste blanche (sans `eval`, avec blocage de `identite.*`) ;
  - calcul conservateur de la durée d'expérience (fusion des chevauchements, aucune supposition `en_cours` sans confirmation) ;
  - absence de fuite des données personnelles dans les journaux, les messages d'erreur et les prompts de correction sémantique.
- **Limites réelles sur le texte libre** :
  - aucun contrôle déterministe ne peut garantir l'absence absolue d'hallucinations dans un texte libre rédigé en langage naturel ;
  - une paraphrase qualitative sans chiffre, nom d'entreprise, compétence technique reconnue ou terme de diplôme/langue détectable peut échapper aux expressions régulières ;
  - la vérification de cohérence lexicale et d'entités sur `faits_utilises` réduit fortement les fausses justifications, mais ne remplace pas une lecture sémantique complète.
  - C'est pourquoi la relecture/édition par le candidat (E2) et le contrôle indépendant de conformité avant envoi (attribué à **E6**) restent indispensables.

---

## 7. Stratégie de correction et de rejet

1. **Erreurs JSON/Pydantic** : gérées par `llm_client.generer_json()` (1 retry max avec message d'erreur Pydantic).
2. **Omissions sûres dans `competences_reordonnees`** (sans ajout ni déplacement) ou **`source` ambiguë d'un mot-clé réel** : corrigées de manière déterministe et tracées dans `corrections` et `avertissements`.
3. **Hallucinations sémantiques** : **1 seule tentative de correction sémantique** est envoyée au LLM avec des messages structurés (sans recopier de données personnelles ni de valeurs brutes non fiables). Si la seconde réponse échoue encore aux contrôles, `ErreurHallucinationDocument` est levée.
4. **Bornes cumulées des appels** :
   - au plus **2 appels** à `generer_json()` (1 initial + 1 correction sémantique) ;
   - au plus **4 tentatives JSON/Pydantic** (2 par appel `generer_json`) ;
   - côté réseau : au plus **4 requêtes HTTP** pour Ollama, ou **12 requêtes HTTP** pour Gemini en comptant les 2 réessais automatiques sur erreur HTTP 503 (`2 * 2 * 3`). En mode `test`, `requetes_http_totales` vaut `0`.

---

## 8. Interfaces avec les autres rôles et besoins de persistance (E3)

- **E1 (Backend)** : intégrer `generer_lettre_motivation` et `adapter_mots_cles_cv` dans les futurs endpoints (`/documents` ou `/candidatures/{id}/documents`), en appelant `verifier_quota("lettres")` avant et `enregistrer_usage(..., "lettres")` uniquement après succès.
- **E2 (Frontend)** : exploiter `texte_final` pour l'éditeur de `DocumentsPage.jsx`, et `faits_utilises` / `mots_cles_mis_en_avant` pour afficher la provenance vérifiée.
- **E3 (Base de données — besoin à prévoir)** : la table `candidatures` actuelle ne stocke que `lettre_motivation` (`Text`). Pour persister l'adaptation du CV et la traçabilité anti-hallucination (`faits_utilises`, `mots_cles_mis_en_avant`, `avertissements`), E3 devra prévoir une table `documents` ou des colonnes JSONB dédiées.
- **E5 (Exportateur PDF/Word)** : l'endpoint authentifié `POST /api/v1/documents/export` reçoit le texte édité et son format (`pdf` ou `docx`), puis renvoie un fichier téléchargeable. Le service `backend/app/services/exportateur_documents.py` produit un PDF avec ReportLab ou un document Word avec `python-docx` ; le contenu est limité à 50 000 caractères et le nom de fichier est normalisé. L'écran E2 transmet le texte affiché/édité à cet endpoint.
- **E6 (Conformité anti-hallucination & e-mail)** : consomme `ResultatGenerationDocument` (`contenu`, `faits_utilises`, `mots_cles_mis_en_avant`, `corrections`, `avertissements`, `metadonnees_llm`) pour réaliser son audit indépendant avant envoi.

---

## 9. Commandes de test (hors ligne)

### En local (Windows PowerShell)
```powershell
$env:PYTHONPATH = "backend"
.\backend\.venv\Scripts\python.exe -m pytest backend\tests\test_controles_documents.py backend\tests\test_generation_documents.py backend\tests\test_llm_optimization.py -v
.\backend\.venv\Scripts\python.exe docs\ia\benchmark\verifier_v2.py
```

### Sous Docker
```bash
docker compose run --rm -e PYTHONPATH=/app -e LLM_PROVIDER=test backend pytest tests/test_controles_documents.py tests/test_generation_documents.py -v
```
