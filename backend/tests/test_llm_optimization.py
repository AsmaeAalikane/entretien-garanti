"""Tests hors ligne des optimisations du client LLM."""

from __future__ import annotations

import json
from pathlib import Path

from app.schemas.cv import ProfilCV
from app.services import llm_client


def setup_function():
    llm_client.vider_cache_llm()


def teardown_function():
    llm_client.vider_cache_llm()


FIXTURE_PROFIL = (
    Path(__file__).resolve().parents[1]
    / "app"
    / "services"
    / "llm_fixtures"
    / "profil_cv_test.json"
)


def _json_profil() -> str:
    return FIXTURE_PROFIL.read_text(encoding="utf-8")


def test_cache_llm_exact_et_isole_les_entrees(monkeypatch, caplog):
    appels = []

    def faux_appel(messages, schema, modele, delai_s, temperature):
        appels.append((modele, messages[0]["content"]))
        return llm_client._Reponse(texte=_json_profil(), tokens_prompt=120, tokens_generes=80)

    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_CACHE_ENABLED", "true")
    monkeypatch.setattr(llm_client, "_appel_ollama", faux_appel)

    def generer(texte):
        return llm_client.generer_json(
            "Traite ce texte : {{TEXTE_CV}}",
            texte,
            ProfilCV,
            controles=False,
            pseudonymiser=False,
        )

    premier = generer("contenu confidentiel A")
    depuis_cache = generer("contenu confidentiel A")
    autre_entree = generer("contenu confidentiel B")

    assert len(appels) == 2
    assert premier.cache_hit is False
    assert depuis_cache.cache_hit is True
    assert depuis_cache.duree_ms >= 0
    assert depuis_cache.tokens_prompt is None
    assert depuis_cache.tokens_generes is None
    assert depuis_cache.requetes_http == 0
    assert depuis_cache.cout_estime_usd == 0.0
    assert autre_entree.cache_hit is False
    assert "contenu confidentiel" not in caplog.text


def test_routage_par_tache_et_plafond_ollama(monkeypatch):
    modele_recu = []
    appel_ollama_reel = llm_client._appel_ollama

    def faux_appel(messages, schema, modele, delai_s, temperature):
        modele_recu.append(modele)
        return llm_client._Reponse(texte=_json_profil())

    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_CACHE_ENABLED", "false")
    monkeypatch.setenv("LLM_MODELE", "modele-general")
    monkeypatch.setenv("LLM_MODELE_DOCUMENT", "modele-document")
    monkeypatch.setattr(llm_client, "_appel_ollama", faux_appel)

    llm_client.generer_json(
        "Prompt",
        "texte",
        ProfilCV,
        controles=False,
        pseudonymiser=False,
        tache="document",
    )
    assert modele_recu == ["modele-document"]

    appels_http = []
    monkeypatch.setenv("LLM_MAX_OUTPUT_TOKENS", "73")
    monkeypatch.setattr(llm_client, "_ollama_supporte_reflexion", lambda *args: False)

    def faux_post_json(url, corps, entetes, delai_s, nom):
        appels_http.append((url, corps))
        return {"message": {"content": "{}"}, "prompt_eval_count": 1, "eval_count": 1}

    monkeypatch.setattr(llm_client, "_post_json", faux_post_json)
    appel_ollama_reel([], {}, "modele-document", 5.0, 0.0)

    assert appels_http[0][1]["stream"] is False
    assert appels_http[0][1]["options"]["num_predict"] == 73


def test_plafond_gemini_et_estimation_cout(monkeypatch):
    appels_http = []
    monkeypatch.setenv("GEMINI_API_KEY", "cle-factice")
    monkeypatch.setenv("LLM_MAX_OUTPUT_TOKENS", "91")

    def faux_post_json(url, corps, entetes, delai_s, nom):
        appels_http.append((url, corps, entetes))
        return {"candidates": [{"content": {"parts": [{"text": json.dumps({"ok": True})}]}}]}

    monkeypatch.setattr(llm_client, "_post_json", faux_post_json)
    llm_client._appel_gemini([{"role": "user", "content": "Prompt"}], {}, "modele", 5.0, 0.0)

    assert appels_http[0][1]["generationConfig"]["maxOutputTokens"] == 91
    assert appels_http[0][2] == {"x-goog-api-key": "cle-factice"}

    monkeypatch.setenv("LLM_COST_INPUT_USD_PER_1M", "1")
    monkeypatch.setenv("LLM_COST_OUTPUT_USD_PER_1M", "2")
    assert llm_client._cout_estime_usd("gemini", 1_000_000, 500_000) == 2.0
