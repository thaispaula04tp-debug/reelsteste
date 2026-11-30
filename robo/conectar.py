"""Conecta o Google Drive uma única vez.

  python -m robo.conectar link            -> mostra o link de autorização
  python -m robo.conectar codigo <URL>    -> troca o código pelo acesso e salva
"""
import json
import os
import sys
import urllib.parse
import urllib.request

from .drive import ESCOPO, Drive
from .token import salvar_refresh_token

REDIRECT = "http://localhost"


def _resumo(texto: str) -> None:
    print(texto)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(texto + "\n")


def link() -> None:
    params = {
        "client_id": os.environ["GOOGLE_CLIENT_ID"],
        "redirect_uri": REDIRECT,
        "response_type": "code",
        "scope": " ".join(ESCOPO),
        "access_type": "offline",
        "prompt": "consent",
    }
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params)
    _resumo("## Passo 1: abra o link abaixo e autorize\n\n"
            f"[👉 Autorizar acesso ao Google Drive]({url})\n\n"
            "No fim, o navegador vai mostrar uma página de erro (\"não é possível acessar localhost\"). "
            "**Isso é normal.** Copie o endereço inteiro da barra do navegador e cole na ação "
            "**2 - Conectar Google (colar endereço)** em até 5 minutos.")


def codigo(texto: str) -> None:
    texto = texto.strip()
    if "code=" in texto:
        texto = urllib.parse.parse_qs(urllib.parse.urlparse(texto).query)["code"][0]
    corpo = urllib.parse.urlencode({
        "code": texto,
        "client_id": os.environ["GOOGLE_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "redirect_uri": REDIRECT,
        "grant_type": "authorization_code",
    }).encode()
    try:
        with urllib.request.urlopen("https://oauth2.googleapis.com/token", corpo) as r:
            dados = json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"O Google recusou o código ({e.read().decode()}). "
                         "Ele vale só uma vez e por poucos minutos: gere um link novo e tente de novo.")
    if "refresh_token" not in dados:
        raise SystemExit("O Google não devolveu o acesso permanente. Gere um link novo e tente de novo.")
    pastas = Drive(dados["refresh_token"]).listar(os.environ["PASTA_RAIZ_ID"])
    salvar_refresh_token(dados["refresh_token"])
    _resumo(f"## ✅ Google Drive conectado\n\nVi {len(pastas)} item(ns) na pasta principal. "
            "O robô já pode rodar.")


if __name__ == "__main__":
    if sys.argv[1] == "link":
        link()
    else:
        codigo(sys.argv[2])
