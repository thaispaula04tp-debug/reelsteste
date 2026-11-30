"""Acesso ao Google Drive da usuária (OAuth com refresh token)."""
import io
import json
import os
import unicodedata

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload, MediaIoBaseUpload

ESCOPO = ["https://www.googleapis.com/auth/drive"]
PASTA_MIME = "application/vnd.google-apps.folder"
ARQ_ESTADO = "_estado_robo.json"


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return " ".join(s.lower().replace("_", " ").replace("-", " ").split())


class Drive:
    def __init__(self, refresh_token: str):
        cred = Credentials(
            token=None,
            refresh_token=refresh_token,
            client_id=os.environ["GOOGLE_CLIENT_ID"],
            client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
            token_uri="https://oauth2.googleapis.com/token",
            scopes=ESCOPO,
        )
        self.s = build("drive", "v3", credentials=cred, cache_discovery=False)

    def listar(self, pasta_id: str, so_pastas: bool = False) -> list[dict]:
        q = f"'{pasta_id}' in parents and trashed = false"
        if so_pastas:
            q += f" and mimeType = '{PASTA_MIME}'"
        itens, token = [], None
        while True:
            r = self.s.files().list(
                q=q, pageSize=1000, pageToken=token,
                fields="nextPageToken, files(id, name, mimeType, size, createdTime)",
                supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
            itens += r.get("files", [])
            token = r.get("nextPageToken")
            if not token:
                return itens

    def subpasta(self, pai_id: str, nome: str) -> str:
        """Acha a subpasta pelo nome (ignora maiúsculas/acentos) ou cria."""
        alvo = _norm(nome)
        for p in self.listar(pai_id, so_pastas=True):
            if _norm(p["name"]) == alvo:
                return p["id"]
        meta = {"name": nome, "mimeType": PASTA_MIME, "parents": [pai_id]}
        return self.s.files().create(body=meta, fields="id", supportsAllDrives=True).execute()["id"]

    def baixar(self, arquivo_id: str, destino: str) -> None:
        req = self.s.files().get_media(fileId=arquivo_id, supportsAllDrives=True)
        with open(destino, "wb") as f:
            d = MediaIoBaseDownload(f, req, chunksize=20 * 1024 * 1024)
            feito = False
            while not feito:
                _, feito = d.next_chunk()

    def enviar(self, caminho: str, pasta_id: str, nome: str, descricao: str = "") -> str:
        meta = {"name": nome, "parents": [pasta_id], "description": descricao}
        media = MediaFileUpload(caminho, mimetype="video/mp4", resumable=True)
        return self.s.files().create(body=meta, media_body=media, fields="id",
                                     supportsAllDrives=True).execute()["id"]

    def enviar_texto(self, texto: str, pasta_id: str, nome: str) -> None:
        media = MediaIoBaseUpload(io.BytesIO(texto.encode()), mimetype="text/plain")
        self.s.files().create(body={"name": nome, "parents": [pasta_id]},
                              media_body=media, supportsAllDrives=True).execute()

    # ---- estado (o que já foi usado) fica num JSON dentro da pasta principal ----
    def ler_estado(self, pasta_id: str) -> tuple[dict, str | None]:
        for a in self.listar(pasta_id):
            if a["name"] == ARQ_ESTADO:
                dados = self.s.files().get_media(fileId=a["id"]).execute()
                return json.loads(dados), a["id"]
        return {}, None

    def salvar_estado(self, pasta_id: str, estado: dict, arquivo_id: str | None) -> None:
        corpo = io.BytesIO(json.dumps(estado, ensure_ascii=False, indent=1).encode())
        media = MediaIoBaseUpload(corpo, mimetype="application/json")
        if arquivo_id:
            self.s.files().update(fileId=arquivo_id, media_body=media).execute()
        else:
            self.s.files().create(body={"name": ARQ_ESTADO, "parents": [pasta_id]},
                                  media_body=media).execute()
