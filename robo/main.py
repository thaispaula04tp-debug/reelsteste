"""Robô diário: pega takes do Drive, gera Reels com frase e devolve pro Drive."""
import os
import random
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .drive import Drive
from .frases import obter_frases
from .render import EXT_FOTO, EXT_VIDEO, montar_reel
from .token import carregar_refresh_token

FUSO = timezone(timedelta(hours=-3))  # Brasília
PASTA_TAKES = "Takes"
PASTA_INSPIRACOES = "Inspirações"
PASTA_PRONTOS = "Reels Prontos"
DIAS_SEM_REPETIR = 3


def _ext(nome: str) -> str:
    return Path(nome).suffix.lower()


def escolher_takes(takes: list[dict], usos: dict, n: int, hoje: str) -> list[dict]:
    limite = (datetime.fromisoformat(hoje) - timedelta(days=DIAS_SEM_REPETIR)).date().isoformat()
    nunca = [t for t in takes if t["id"] not in usos]
    descansados = [t for t in takes if t["id"] in usos and usos[t["id"]]["ultimo"] <= limite]
    recentes = [t for t in takes if t["id"] in usos and usos[t["id"]]["ultimo"] > limite]
    random.shuffle(nunca)
    random.shuffle(descansados)
    descansados.sort(key=lambda t: usos[t["id"]]["vezes"])
    recentes.sort(key=lambda t: usos[t["id"]]["ultimo"])
    fila = nunca + descansados + recentes
    escolhidos = []
    while len(escolhidos) < n and fila:   # poucos takes: reaproveita com outra frase
        escolhidos += fila[: n - len(escolhidos)]
    return escolhidos


def main() -> None:
    raiz = os.environ["PASTA_RAIZ_ID"]
    qtd = int(os.environ.get("QTD_VIDEOS") or 5)
    fonte = os.environ.get("FONTE") or "figtree"
    estilo = os.environ.get("ESTILO_TEXTO") or "contorno"
    agora = datetime.now(FUSO)
    hoje = agora.date().isoformat()

    drive = Drive(carregar_refresh_token())
    id_takes = drive.subpasta(raiz, PASTA_TAKES)
    id_insp = drive.subpasta(raiz, PASTA_INSPIRACOES)
    id_prontos = drive.subpasta(raiz, PASTA_PRONTOS)

    # takes: arquivos da pasta Takes e de subpastas dela (1 nível)
    itens = drive.listar(id_takes)
    for p in [i for i in itens if i["mimeType"].endswith("folder")]:
        itens += drive.listar(p["id"])
    takes = [i for i in itens if _ext(i["name"]) in EXT_VIDEO | EXT_FOTO]
    if not takes:
        print("Nenhum take na pasta Takes. Nada a fazer.")
        return

    estado, id_estado = drive.ler_estado(raiz)
    usos = estado.setdefault("takes", {})
    usadas = estado.setdefault("frases_usadas", [])

    tmp = Path(tempfile.mkdtemp())

    # inspirações: prints (imagens) e arquivos .txt
    insp_imgs, insp_txt = [], []
    arquivos_insp = drive.listar(id_insp)
    random.shuffle(arquivos_insp)
    for a in arquivos_insp:
        e = _ext(a["name"])
        if e in EXT_FOTO and len(insp_imgs) < 12:
            destino = tmp / f"insp_{a['id']}{e}"
            drive.baixar(a["id"], str(destino))
            insp_imgs.append(destino)
        elif e == ".txt" and len(insp_txt) < 10:
            destino = tmp / f"insp_{a['id']}.txt"
            drive.baixar(a["id"], str(destino))
            insp_txt.append(destino.read_text(encoding="utf-8", errors="ignore")[:3000])

    frases = obter_frases(qtd, insp_imgs, insp_txt, usadas)
    escolhidos = escolher_takes(takes, usos, len(frases), hoje)

    id_dia = drive.subpasta(id_prontos, hoje)
    ja_existem = len(drive.listar(id_dia))
    baixados: dict[str, Path] = {}
    feitos = 0
    for i, (take, frase) in enumerate(zip(escolhidos, frases), start=1):
        try:
            if take["id"] not in baixados:
                destino = tmp / f"take_{take['id']}{_ext(take['name'])}"
                drive.baixar(take["id"], str(destino))
                baixados[take["id"]] = destino
            saida = tmp / f"reel_{i:02d}.mp4"
            dur = montar_reel(baixados[take["id"]], frase, saida, fonte=fonte, estilo=estilo)
            nome = f"{hoje}_{ja_existem + i:02d}.mp4"
            drive.enviar(str(saida), id_dia, nome, descricao=f"Frase: {frase}\nTake: {take['name']}")
        except Exception as e:
            print(f"[erro] take {take['name']}: {e}")
            continue
        u = usos.setdefault(take["id"], {"nome": take["name"], "vezes": 0})
        u["vezes"] += 1
        u["ultimo"] = hoje
        usadas.append(frase)
        feitos += 1
        print(f"OK {nome} ({dur:.1f}s) — {take['name']} — {frase!r}")

    estado["frases_usadas"] = usadas[-500:]
    estado["ultima_execucao"] = agora.isoformat(timespec="minutes")
    drive.salvar_estado(raiz, estado, id_estado)
    print(f"Pronto: {feitos} vídeo(s) em '{PASTA_PRONTOS}/{hoje}'.")
    if feitos == 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
