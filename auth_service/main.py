import os
import jwt
import requests
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.responses import RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from dotenv import load_dotenv

from database import engine, get_db, Base
from models import User

load_dotenv()

# ---------- Configuração ----------

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8000/auth/callback")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5500/index.html")

JWT_SECRET = os.getenv("JWT_SECRET", "change-me-in-production")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"

# ---------- App ----------

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Auth Service", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # em produção, restringir ao domínio do frontend
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


# ---------- 1. Login Page -> redireciona para o Google ----------

@app.get("/auth/login")
def login():
    """Passo 1: redireciona o utilizador para o ecrã de consentimento do Google."""
    params = {
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "email profile",
        "access_type": "offline",
        "prompt": "consent",
    }
    url = f"{GOOGLE_AUTH_URL}?{urlencode(params)}"
    return RedirectResponse(url)


# ---------- 2-7. Callback: code -> access_token -> userinfo -> users.db ----------

@app.get("/auth/callback")
def callback(code: str, db: Session = Depends(get_db)):
    """
    Passos 2-7 do diagrama:
    2. recebe 'code' do Google
    3. troca code + client_secret + client_id por access_token
    4-5. obtém o access_token
    6. usa o access_token para obter { userid, name, avatar }
    7. POST -> users.db (cria o utilizador se não existir)
    """
    if not code:
        raise HTTPException(status_code=400, detail="Código de autorização em falta")

    # 3. Trocar o code pelo access_token
    token_response = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "code": code,
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "redirect_uri": GOOGLE_REDIRECT_URI,
            "grant_type": "authorization_code",
        },
    )
    token_data = token_response.json()

    if "error" in token_data:
        raise HTTPException(status_code=400, detail=f"Erro OAuth: {token_data.get('error_description', token_data['error'])}")

    access_token = token_data["access_token"]

    # 6. Obter dados do utilizador
    userinfo_response = requests.get(
        GOOGLE_USERINFO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
    )
    google_user = userinfo_response.json()

    google_id = google_user.get("id")
    email = google_user.get("email")
    name = google_user.get("name")
    avatar_url = google_user.get("picture")

    if not google_id or not email:
        raise HTTPException(status_code=400, detail="Não foi possível obter os dados do utilizador")

    # 7. Criar utilizador em users.db (ou atualizar se já existir)
    user = db.query(User).filter(
        User.provider == "google",
        User.provider_id == google_id,
    ).first()

    if user is None:
        user = User(
            provider="google",
            provider_id=google_id,
            name=name,
            email=email,
            avatar_url=avatar_url,
            client_id=GOOGLE_CLIENT_ID,
        )
        db.add(user)
        print(f"[auth_service] Novo utilizador criado: {email}")
    else:
        user.name = name
        user.avatar_url = avatar_url
        print(f"[auth_service] Utilizador existente: {email}")

    db.commit()
    db.refresh(user)

    # Emitir o JWT da nossa app (sessão própria)
    session_token = _create_session_token(user)

    # 8. Redirect to dashboard Page — com o token na query string
    redirect_url = f"{FRONTEND_URL}?token={session_token}"
    return RedirectResponse(redirect_url)


# ---------- /auth/me: usado pelo frontend para validar a sessão ----------

@app.get("/auth/me")
def me(authorization: str = Header(None), db: Session = Depends(get_db)):
    """Recebe 'Authorization: Bearer <token>' e devolve os dados do utilizador autenticado."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Token em falta")

    token = authorization.replace("Bearer ", "")

    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Sessão expirada, faça login novamente")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Token inválido")

    user = db.query(User).filter(User.id == payload["sub"]).first()
    if not user:
        raise HTTPException(status_code=404, detail="Utilizador não encontrado")

    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "avatar_url": user.avatar_url,
        "provider": user.provider,
    }


# ---------- Helpers ----------

def _create_session_token(user: User) -> str:
    payload = {
        "sub": user.id,
        "email": user.email,
        "name": user.name,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
