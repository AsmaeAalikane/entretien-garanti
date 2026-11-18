import os
from backend.app.nlp.parser.profile_validator import parse_cv

# Mets le chemin vers un CV de test placé dans ton dossier data/cvs/
cv_filename = "asmaeaalikane_cv.pdf"  # Remplace par le nom exact de ton fichier
cv_path = os.path.join("data", "cvs", cv_filename)

if __name__ == "__main__":
    try:
        print(f"⏳ Analyse en cours du CV : {cv_path} ...")
        profile = parse_cv(cv_path)
        
        print("\n✅ CV analysé et validé avec succès !")
        print("-" * 50)
        print(profile.model_dump_json(indent=2))
        
    except Exception as e:
        print(f"❌ Erreur lors du parsing : {e}")