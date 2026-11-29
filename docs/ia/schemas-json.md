# Format JSON du profil CV (`ProfilCV` v1.0)

Sert à : définir exactement ce que le LLM renvoie quand il lit un CV. Pour : E4, E1, E2, E3, E5, E6. Version 1.3 (stockage dans l'enveloppe ParsedCVSchema), 2026-11-28. Code : [`backend/app/schemas/cv.py`](../../backend/app/schemas/cv.py). Questions à E3 et E5 : [demandes-aux-autres-roles.md](demandes-aux-autres-roles.md).

**Le LLM recopie le CV dans des cases. Il n'invente rien, ne rédige rien, ne calcule rien.** Une information absente vaut `null` (ou `[]` pour une liste), jamais `""` : le code remplace les `""` restants et retire les éléments vides.

## Exemple complet (fictif, dans l'ordre officiel des champs)

```json
{
  "schema_version": "1.0",
  "langue_cv": "fr",
  "identite": {
    "nom_complet": "Sara Benali", "email": "sara.benali@exemple.com", "telephone": "+212600000000",
    "ville": "Casablanca", "pays": "Maroc",
    "liens": { "linkedin": null, "github": "github.com/sbenali", "portfolio": null }
  },
  "titre_profil": "Étudiante en Master Data Analytics & IA",
  "resume": null,
  "competences": { "techniques": ["Python", "SQL"], "outils": ["Pandas", "Power BI"], "transversales": ["Travail en équipe"] },
  "experiences": [{
    "poste": "Stagiaire Data Analyst", "entreprise": "Société X", "lieu": "Casablanca", "type_contrat": "stage",
    "date_debut": "2025-07", "date_fin": "2025-09", "en_cours": false,
    "missions": ["Création de tableaux de bord"], "realisations": ["Réduction de 30 % du temps de reporting"], "technologies": ["Power BI"]
  }],
  "formations": [{
    "diplome": "Master Data Analytics & IA", "niveau": "Bac+5", "etablissement": "Université Y", "domaine": "Data Science",
    "lieu": "Casablanca", "date_debut": "2025-09", "date_fin": null, "en_cours": true, "mention": null
  }],
  "projets": [{ "nom": "Projet Z", "description": "…", "technologies": ["Python"], "lien": null, "date": "2026-10" }],
  "certifications": [{ "nom": "Certification A", "organisme": "Organisme B", "date": "2025-03" }],
  "langues": [{ "langue": "Français", "niveau": "C1" }, { "langue": "Anglais", "niveau": "B2" }],
  "informations_pratiques": { "permis_conduire": "B", "mobilite": "Maroc", "disponibilite": "2027-02" },
  "centres_interet": ["Photographie"]
}
```

## Les champs

| Bloc | Champs | Règle |
|---|---|---|
| racine | `schema_version`, `langue_cv` | `schema_version` est rempli par le code (`"1.0"`) ; `langue_cv` : `"fr"`, `"en"`… |
| `identite` | `nom_complet`, `email`, `telephone`, `ville`, `pays`, `liens` | Recopiés. Le pays n'est jamais déduit de la ville ni de la nationalité ; s'il manque, le code le recopie s'il est écrit sur la ligne de la ville (liste d'environ 80 pays, sinon `null`). |
| racine | `titre_profil`, `resume` | **Recopiés** du CV, sinon `null`. Jamais rédigés. |
| `competences` | `techniques`, `outils`, `transversales` | Seulement si **citées** dans le CV. |
| `experiences[]` | `poste`, `entreprise`, `lieu`, `type_contrat`, `date_debut`, `date_fin`, `en_cours`, `missions`, `realisations`, `technologies` | Missions et réalisations recopiées, jamais reformulées. |
| `formations[]` | `diplome`, `niveau`, `etablissement`, `domaine`, `lieu`, `date_debut`, `date_fin`, `en_cours`, `mention` | Recopiés. |
| autres | `projets`, `certifications`, `langues`, `informations_pratiques`, `centres_interet` | Recopiés. |

**Listes fermées** (sinon `null`) : `type_contrat` = `stage`, `cdi`, `cdd`, `alternance`, `freelance`, `benevolat`, `autre` ; niveau de langue = `A1` … `C2`, `natif` ; niveau de formation = `Bac`, `Bac+2`, `Bac+3`, `Bac+5`, `Doctorat`, `autre`.

## Règles essentielles

1. **Aucun champ obligatoire.** Un CV presque vide donne un JSON presque vide.
2. **Une compétence seulement souhaitée ou déduite n'est pas une compétence.** Par exemple, « Data Scientist » ne permet pas d'ajouter « Python ».
3. **Jamais** de date de naissance, d'âge, de nationalité, de situation familiale ni de photo (minimisation, Loi 09-08, RGPD). Le schéma n'a pas de case pour elles, et tout champ inconnu est refusé.
4. **Dates** au format `"AAAA-MM"`, ou `"AAAA"` si le mois n'est pas écrit : on n'invente jamais de mois.
5. Si `en_cours` vaut `true`, alors `date_fin` vaut `null` (contrôlé par Pydantic).
6. **Profondeur maximale de 3 niveaux**, parce que les petits modèles se trompent sur les structures profondes.
7. **Le code calcule** les années d'expérience et le score de matching, jamais le LLM.
8. **L'ordre des champs est fixe** : le même dans `cv.py` et dans le gabarit du prompt. Sinon, avec `format`, un champ placé trop tôt n'est jamais produit.

## Niveau de diplôme : le modèle recopie, le code déduit

Avec le prompt v2, le modèle remplit `niveau` **seulement s'il est écrit** dans le CV (« Bac+5 », « Bac+2 », « Bac »). Sinon, le code le déduit de l'intitulé du diplôme ([`controles_profil.py`](../../backend/app/services/controles_profil.py), contrôles activés par défaut).

**Table des diplômes** (mot de l'intitulé → niveau) : doctorat, phd → `Doctorat` ; ingénieur, master, msc, mastère → `Bac+5` ; licence, bachelor, bsc, ba → `Bac+3` ; dut, bts, deug → `Bac+2` ; baccalauréat, bac → `Bac` ; aucun de ces mots → `null`.

## Qui utilise quoi

E5 fournit le texte du CV ; l'extraction remplit `ProfilCV` via [`llm_client`](llm-client.md). E3 stocke le profil dans l'enveloppe `ParsedCVSchema` : identifiants, statut, métadonnées et texte nettoyé sont remplis par le code, et `profil` contient ce `ProfilCV` (colonne JSONB `profil` de la table `profils`, voir [SPECIFICATIONS_PARSEUR_CV.md](../SPECIFICATIONS_PARSEUR_CV.md)). E1 et E2 l'exposent et l'affichent, et l'utilisateur peut le corriger. E6 vérifie la validation, l'absence d'invention et l'absence de données interdites.

## Autres sorties du LLM (brouillons v0)

| Sortie (étape) | Champs | Règle anti-invention |
|---|---|---|
| Explication du score (S3) | `resume`, `points_forts[]`, `points_a_ameliorer[]` | Citer seulement les éléments fournis ; aucun chiffre |
| Lettre (S4) | `objet`, `salutation`, `corps[]`, `formule_politesse`, `faits_utilises[]` (`fait`, `source`) | Chaque fait a sa source dans le profil, ex. `experiences[0].missions[1]` |
| Mots-clés (S4) | `mots_cles_mis_en_avant[]` (`mot_cle`, `source`), `competences_reordonnees[]` | Aucun mot-clé absent du profil |
| Questions d'entretien (S5) | `questions[]` : `question`, `categorie`, `element_du_profil_lie`, `conseil_reponse` | Liées à un élément du profil |
