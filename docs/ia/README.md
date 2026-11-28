# Documentation IA (rôle E4)

Sert à : résumer la partie IA en 11 lignes et lister tous les fichiers de ce dossier. Pour : toute l'équipe. Version 2.3 (ajout du matching), 2026-11-22.

## En bref

1. L'IA lit le texte d'un CV et le range dans un JSON fixe : `ProfilCV` ([schemas-json.md](schemas-json.md)), stocké dans l'enveloppe `ParsedCVSchema` (champ `profil`).
2. Le LLM recopie : il n'invente rien et ne calcule rien. Le code calcule les scores et les durées.
3. Par défaut, le modèle tourne en local avec Ollama (`qwen3.5:4b`) : c'est privé, mais lent ([choix-llm.md](choix-llm.md)).
4. Gemini est rapide, mais **réservé aux CV fictifs**.
5. Dans le code, un seul point d'entrée : `llm_client`. Le mode se choisit avec `LLM_PROVIDER` ([llm-client.md](llm-client.md)).
6. Piège : si `.env` n'est pas chargé par l'application, le mode devient `ollama` en silence.
7. Aucune donnée sensible n'est extraite (naissance, nationalité, famille, photo) ; nom, e-mail, téléphone et liens sont masqués avant l'appel au LLM ([llm-client.md](llm-client.md)).
8. Les mesures réelles sont dans [benchmark/resultats.md](benchmark/resultats.md) ; le modèle et les seuils restent à confirmer.
9. Prompt par défaut : v2, avec des contrôles côté code ; mesuré sur 6 CV fictifs, une mesure par cas ([strategie-prompts.md](strategie-prompts.md)).
10. Les questions ouvertes aux autres rôles sont dans [demandes-aux-autres-roles.md](demandes-aux-autres-roles.md).
11. Matching CV / offres : similarité cosinus, sans LLM, score 0-100 et explication calculés par le code ([matching.md](matching.md)).

## Index

| Fichier | Rôle | État |
|---|---|---|
| [README.md](README.md) | Ce résumé et l'index | prêt |
| [choix-llm.md](choix-llm.md) | Modèle, raisons, Gemini, seuils, plan de repli, installation | à valider (modèle, seuils) |
| [llm-client.md](llm-client.md) | Les 3 modes, les variables, les protections, testé ou non | à valider (proposition) |
| [schemas-json.md](schemas-json.md) | Le profil CV et ses règles ; formats v0 des autres sorties | prêt (profil) ; brouillon (autres sorties) |
| [strategie-prompts.md](strategie-prompts.md) | Principes, les prompts (v2 par défaut, v1 disponible), contrôles côté code | prêt |
| [matching.md](matching.md) | Matching CV / offres : fonctionnement, modèle retenu, mesures, limites, appel par E1 | à valider (bornes du score) |
| [demandes-aux-autres-roles.md](demandes-aux-autres-roles.md) | Questions par rôle | en attente de réponses |
| [benchmark/resultats.md](benchmark/resultats.md) | Synthèse des mesures (dont v1 / v2), conclusions, historique | prêt |
| [benchmark/benchmark_cv.py](benchmark/benchmark_cv.py) | Script de mesure des modèles Ollama | prêt |
| [benchmark/verifier_schema_cv.py](benchmark/verifier_schema_cv.py) | 24 vérifications sans modèle | prêt |
| [benchmark/verifier_v2.py](benchmark/verifier_v2.py) | 40 vérifications sans modèle : prompt v2, contrôles, pays, `llm_client` | prêt |
| [benchmark/verifier_matching.py](benchmark/verifier_matching.py) | 44 vérifications du matching, sans LLM ni réseau, et mesures de durée | prêt |
| [benchmark/verifier_enveloppe.py](benchmark/verifier_enveloppe.py) | 22 vérifications de l'enveloppe ParsedCVSchema + ProfilCV, alignée avec la table `profils`, sans base ni réseau | prêt |
| [benchmark/verifier_pseudonymisation.py](benchmark/verifier_pseudonymisation.py) | 31 vérifications de la pseudonymisation avant l'appel au LLM (Ollama et Gemini), sans modèle ni réseau | prêt |
| [benchmark/offres_fictives.json](benchmark/offres_fictives.json) | 8 offres fictives au format `NormalizedOffer` (4 FR, 4 EN) | prêt |
| [benchmark/exemples/cv1_sortie_reference.json](benchmark/exemples/cv1_sortie_reference.json) | Sortie attendue du CV 1, écrite à la main | prêt |
| [benchmark/cvs_fictifs/attendus.json](benchmark/cvs_fictifs/attendus.json) | Valeurs attendues pour chaque CV | prêt |
| [benchmark/cvs_fictifs/cv1_etudiant_fr.txt](benchmark/cvs_fictifs/cv1_etudiant_fr.txt) | CV fictif : étudiante | prêt |
| [benchmark/cvs_fictifs/cv2_experimente_desordonne.txt](benchmark/cvs_fictifs/cv2_experimente_desordonne.txt) | CV fictif : deux colonnes, données sensibles à ignorer | prêt |
| [benchmark/cvs_fictifs/cv3_anglais.txt](benchmark/cvs_fictifs/cv3_anglais.txt) | CV fictif en anglais | prêt |
| [benchmark/cvs_fictifs/cv4_presque_vide.txt](benchmark/cvs_fictifs/cv4_presque_vide.txt) | CV fictif presque vide | prêt |
| [benchmark/cvs_fictifs/cv5_piege.txt](benchmark/cvs_fictifs/cv5_piege.txt) | CV fictif piégé | prêt |
| [benchmark/cvs_fictifs/cv6_en_data_engineer.txt](benchmark/cvs_fictifs/cv6_en_data_engineer.txt) | CV fictif en anglais (profil expérimenté) | prêt |
