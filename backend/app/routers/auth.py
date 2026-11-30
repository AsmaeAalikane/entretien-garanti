from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.database.session import get_db
from app.models import Utilisateur
from app.schemas.user import Token, UserCreate, UserOut

router = APIRouter(prefix="/auth", tags=["Authentification"])


def _user_out(user: Utilisateur) -> UserOut:
    nom_complet = " ".join(partie for partie in (user.prenom, user.nom) if partie)
    if user.prenom == user.nom:
        nom_complet = user.prenom
    return UserOut(
        id=user.id_utilisateur,
        email=user.email,
        full_name=nom_complet or None,
        created_at=None,
    )


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(data: UserCreate, db: Session = Depends(get_db)):
    if db.query(Utilisateur).filter(Utilisateur.email == data.email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Cet e-mail est déjà utilisé"
        )
    nom_complet = (data.full_name or "").strip()
    parties = nom_complet.split(maxsplit=1)
    prenom = parties[0] if parties else data.email.split("@", maxsplit=1)[0]
    nom = parties[1] if len(parties) > 1 else prenom
    user = Utilisateur(
        email=data.email,
        nom=nom,
        prenom=prenom,
        mot_de_passe_hache=hash_password(data.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _user_out(user)


@router.post("/login", response_model=Token)
def login(
    form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)
):
    # OAuth2PasswordRequestForm nomme le champ "username" : on y met l'e-mail
    user = db.query(Utilisateur).filter(Utilisateur.email == form.username).first()
    if not user or not verify_password(form.password, user.mot_de_passe_hache):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou mot de passe incorrect",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return Token(access_token=create_access_token(user.id_utilisateur))


@router.get("/me", response_model=UserOut)
def me(current_user: Utilisateur = Depends(get_current_user)):
    return _user_out(current_user)
