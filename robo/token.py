"""Guarda o acesso ao Drive (refresh token) criptografado no repositório.

A chave vem do segredo GOOGLE_CLIENT_SECRET, que só existe nos Secrets do GitHub.
"""
import base64
import hashlib
import os
from pathlib import Path

from cryptography.fernet import Fernet

ARQUIVO = Path(__file__).resolve().parent.parent / "token_google.enc"


def _fernet() -> Fernet:
    segredo = os.environ["GOOGLE_CLIENT_SECRET"].encode()
    chave = base64.urlsafe_b64encode(hashlib.sha256(b"reelsteste:" + segredo).digest())
    return Fernet(chave)


def salvar_refresh_token(token: str) -> None:
    ARQUIVO.write_bytes(_fernet().encrypt(token.encode()))


def carregar_refresh_token() -> str:
    if os.environ.get("GOOGLE_REFRESH_TOKEN"):
        return os.environ["GOOGLE_REFRESH_TOKEN"]
    if not ARQUIVO.exists():
        raise SystemExit("Google ainda não conectado: rode a ação '1 - Conectar Google'.")
    return _fernet().decrypt(ARQUIVO.read_bytes()).decode()
