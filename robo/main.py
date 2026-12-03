"""Robô diário: pega takes do Drive, gera Reels com frase e devolve pro Drive."""
import os
import random
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .drive import Drive
from .frases import _banco, obter_frases
from .render import EXT_FOTO, EXT_VIDEO, montar_montagem, montar_reel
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


def avisar_frases_acabando(drive: Drive, id_dia: str, restantes: int, qtd: int) -> None:
    """Quando o banco aprovado não dá pro próximo dia, avisa no Drive e por e-mail (issue no GitHub)."""
    titulo = "⚠️ Frases acabando: aprovar frases novas"
    texto = (f"Sobraram só {restantes} frase(s) aprovada(s) que ainda não foram usadas "
             f"(o robô faz {qtd} vídeo(s) por dia).\n"
             "Peça frases novas ao Claude, aprove e ele coloca no banco (frases_banco.txt). "
             "Enquanto isso o robô volta a repetir as frases antigas.")
    try:
        drive.enviar_texto(texto, id_dia, "⚠️ FRASES ACABANDO - aprovar novas.txt")
    except Exception as e:
        print(f"[aviso] não consegui criar o aviso no Drive: {e}")
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not (token and repo):
        return
    import json
    import urllib.request
    cab = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/issues?state=open", headers=cab)
        abertas = json.load(urllib.request.urlopen(req))
        if any(i.get("title") == titulo for i in abertas):
            return
        corpo = json.dumps({"title": titulo, "body": texto}).encode()
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/issues", data=corpo,
                                     headers=cab, method="POST")
        urllib.request.urlopen(req)
    except Exception as e:
        print(f"[aviso] não consegui abrir o aviso no GitHub: {e}")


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

    # 1 em cada N vídeos vira montagem de mini takes de ~1 s (N = MONTAGEM_A_CADA, padrão 5)
    a_cada = max(1, int(os.environ.get("MONTAGEM_A_CADA") or 5))
    pedido = (os.environ.get("MONTAGENS") or "").strip()
    n_videos = len(escolhidos)
    if pedido.isdigit():
        k = min(int(pedido), n_videos)
    else:
        k = n_videos // a_cada + (1 if random.random() < (n_videos % a_cada) / a_cada else 0)
    indices_montagem = set(random.sample(range(1, n_videos + 1), k)) if k else set()
    videos = [t for t in takes if _ext(t["name"]) in EXT_VIDEO] or takes

    id_dia = drive.subpasta(id_prontos, hoje)
    ja_existem = len(drive.listar(id_dia))
    baixados: dict[str, Path] = {}
    feitos = 0
    for i, (take, frase) in enumerate(zip(escolhidos, frases), start=1):
        try:
            if i in indices_montagem:
                extras = [t for t in videos if t["id"] != take["id"]]
                random.shuffle(extras)
                cortes = random.randint(5, 7)
                grupo = [take] + extras[: cortes - 1]
                while len(grupo) < cortes:   # poucos takes: repete com outro trecho
                    grupo.append(random.choice(grupo))
                random.shuffle(grupo)
            else:
                grupo = [take]
            for t in grupo:
                if t["id"] not in baixados:
                    destino = tmp / f"take_{t['id']}{_ext(t['name'])}"
                    drive.baixar(t["id"], str(destino))
                    baixados[t["id"]] = destino
            saida = tmp / f"reel_{i:02d}.mp4"
            if len(grupo) > 1:
                dur = montar_montagem([baixados[t["id"]] for t in grupo], frase, saida,
                                      fonte=fonte, estilo=estilo)
                origem = f"montagem de {len(grupo)} cortes: " + ", ".join(t["name"] for t in grupo)
            else:
                dur = montar_reel(baixados[take["id"]], frase, saida, fonte=fonte, estilo=estilo)
                origem = take["name"]
            nome = f"{hoje}_{ja_existem + i:02d}.mp4"
            drive.enviar(str(saida), id_dia, nome, descricao=f"Frase: {frase}\nTake: {origem}")
        except Exception as e:
            print(f"[erro] take {take['name']}: {e}")
            continue
        for t in {t["id"]: t for t in grupo}.values():
            u = usos.setdefault(t["id"], {"nome": t["name"], "vezes": 0})
            u["vezes"] += 1
            u["ultimo"] = hoje
        usadas.append(frase)
        feitos += 1
        print(f"OK {nome} ({dur:.1f}s) — {origem} — {frase!r}")

    estado["frases_usadas"] = usadas[-500:]
    estado["ultima_execucao"] = agora.isoformat(timespec="minutes")
    drive.salvar_estado(raiz, estado, id_estado)
    restantes = len([b for b in _banco() if b not in usadas])
    if restantes < qtd:
        print(f"[aviso] só {restantes} frase(s) aprovada(s) nova(s) no banco.")
        avisar_frases_acabando(drive, id_dia, restantes, qtd)
    print(f"Pronto: {feitos} vídeo(s) em '{PASTA_PRONTOS}/{hoje}'.")
    if feitos == 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
