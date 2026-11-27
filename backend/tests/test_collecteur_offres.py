import pytest
from app.services.collecteur_offres import AgentCollecte

def test_analyser_offre_intelligente():
    agent = AgentCollecte()
    titre = "Lead Data Engineer Python / Spark / AWS"
    desc = (
        "Nous recherchons un ingénieur Bac+5 avec 5 ans d'expérience en Data Engineering. "
        "Compétences requises : Python, SQL, Docker, Apache Spark, Kafka et AWS. "
        "Poste en télétravail (remote) sous contrat CDI."
    )
    resultat = agent._analyser_offre_intelligente(titre, desc)

    assert "Python" in resultat["competences_demandees"]
    assert "Apache Spark" in resultat["competences_demandees"]
    assert "AWS" in resultat["competences_demandees"]
    assert "Docker" in resultat["competences_demandees"]
    assert "5 ans" in resultat["experience_demandee"]
    assert "Bac+5" in resultat["formation_demandee"]
    assert resultat["mode_travail"] == "Remote"
    assert resultat["type_contrat"] == "CDI"

def test_verifier_doublons():
    agent = AgentCollecte()
    offres = [
        {
            "titre": "Data Engineer",
            "entreprise": "Capgemini",
            "ville": "Casablanca",
            "url": "https://example.com/1",
            "reference_externe": "REF-001"
        },
        {
            "titre": "Data Engineer",
            "entreprise": "Capgemini",
            "ville": "Casablanca",
            "url": "https://example.com/2",
            "reference_externe": "REF-002"
        },
        {
            "titre": "Data Analyst",
            "entreprise": "CGI",
            "ville": "Rabat",
            "url": "https://example.com/3",
            "reference_externe": "REF-003"
        }
    ]
    uniques = agent.verifierDoublons(offres)
    assert len(uniques) == 2
    assert uniques[0]["titre"] == "Data Engineer"
    assert uniques[1]["titre"] == "Data Analyst"
    assert "hash_dedup" in uniques[0]

def test_nettoyer_offres():
    agent = AgentCollecte()
    offres = [
        {
            "source": "Test",
            "titre": "  Data Scientist   Senior  ",
            "entreprise": "  Inwi ",
            "ville": "rabat",
            "description": "Analyse de données et machine learning",
            "competences_demandees": ["Python", "Machine Learning"],
            "url": "https://example.com/ds",
            "date_publication": "15 novembre 2026",
            "type_contrat": "cdi",
            "mode_travail": "hybride"
        },
        {
            # Offre incomplète (sans compétences) -> doit être rejetée
            "titre": "Invalide",
            "entreprise": "Test",
            "url": "https://example.com/invalid",
            "competences_demandees": []
        }
    ]
    propres = agent.nettoyerOffres(offres)
    assert len(propres) == 1
    assert propres[0]["titre"] == "Data Scientist Senior"
    assert propres[0]["entreprise"] == "Inwi"
    assert propres[0]["ville"] == "Rabat"
    assert propres[0]["date_publication"] == "2026-11-15"
    assert propres[0]["type_contrat"] == "CDI"
    assert propres[0]["mode_travail"] == "Hybride"

def test_fallback_local():
    agent = AgentCollecte()
    # Mot-clé qui correspond aux offres de démo
    offres = agent._charger_fallback("Data", "Casablanca")
    assert len(offres) > 0
    for o in offres:
        assert "titre" in o
        assert "competences_demandees" in o
