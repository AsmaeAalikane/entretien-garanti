from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import Formule, Utilisateur
from app.schemas.abonnement import AbonnementReponse, ChangementFormule, FormuleReponse
from app.services.plan_manager import changer_formule
from app.services.quotas import construire_abonnement, formule_en_reponse

router = APIRouter(tags=["Abonnement"])


@router.get("/formules", response_model=list[FormuleReponse])
def lister_formules(
    db: Session = Depends(get_db),
    _utilisateur: Utilisateur = Depends(get_current_user),
) -> list[FormuleReponse]:
    """Liste les formules actives et leurs limites mensuelles."""
    formules = db.scalars(
        select(Formule).where(Formule.active.is_(True)).order_by(Formule.id_formule)
    ).all()
    return [formule_en_reponse(formule) for formule in formules]


@router.get("/abonnement", response_model=AbonnementReponse)
def lire_abonnement(
    db: Session = Depends(get_db),
    utilisateur: Utilisateur = Depends(get_current_user),
) -> AbonnementReponse:
    """Renvoie la formule actuelle, l'utilisation du mois et la date de renouvellement."""
    return construire_abonnement(db, utilisateur)


@router.put("/abonnement", response_model=AbonnementReponse)
def modifier_abonnement(
    demande: ChangementFormule,
    db: Session = Depends(get_db),
    utilisateur: Utilisateur = Depends(get_current_user),
) -> AbonnementReponse:
    """Change de formule ; les compteurs du mois sont conservés."""
    changer_formule(db, utilisateur, demande.id_formule)
    db.commit()
    return construire_abonnement(db, utilisateur)
