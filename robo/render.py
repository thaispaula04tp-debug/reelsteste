"""Monta um Reel vertical (1080x1920, até 7 s) a partir de 1 take + 1 frase."""
import json
import random
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

W, H = 1080, 1920
FPS = 30
DURACAO_MAX = 7.0
DURACAO_FOTO = 6.0

RAIZ = Path(__file__).resolve().parent.parent
FONTES = {
    "figtree": RAIZ / "fonts" / "Figtree.ttf",
    "montserrat": RAIZ / "fonts" / "Montserrat.ttf",
    "nunito": RAIZ / "fonts" / "NunitoSans.ttf",
}

EXT_VIDEO = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm", ".3gp"}
EXT_FOTO = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}


def _fonte(nome: str, tamanho: int, peso: str = "ExtraBold") -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONTES[nome]), tamanho)
    try:
        f.set_variation_by_name(peso)
    except Exception:
        pass
    return f


def _quebrar(texto: str, fonte, largura_max: int) -> list[str]:
    linhas = []
    for paragrafo in texto.split("\n"):
        palavras = paragrafo.split()
        if not palavras:
            linhas.append("")
            continue
        atual = palavras[0]
        for p in palavras[1:]:
            teste = f"{atual} {p}"
            if fonte.getlength(teste) <= largura_max:
                atual = teste
            else:
                linhas.append(atual)
                atual = p
        linhas.append(atual)
    return linhas


def imagem_texto(frase: str, fonte: str = "figtree", saida: Path | None = None,
                 estilo: str = "contorno") -> Path:
    """PNG transparente 1080x1920 com a frase em branco.

    estilo: "contorno" (linha preta fininha em volta das letras) ou "branco" (só branco).
    """
    largura_max = 860          # margem pros ícones da direita
    altura_max = 820
    tamanho = 74
    while True:
        f = _fonte(fonte, tamanho)
        linhas = _quebrar(frase, f, largura_max)
        alt_linha = int(tamanho * 1.12)
        altura = alt_linha * len(linhas)
        if altura <= altura_max or tamanho <= 50:
            break
        tamanho -= 4

    centro_y = int(H * 0.56)   # um pouco abaixo do meio, como nos exemplos
    topo = centro_y - altura // 2

    final = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(final)
    contorno = max(2, round(tamanho / 30)) if estilo == "contorno" else 0
    for i, linha in enumerate(linhas):
        y = topo + i * alt_linha
        x = (W - f.getlength(linha)) / 2
        d.text((x, y), linha, font=f, fill=(255, 255, 255, 255),
               stroke_width=contorno, stroke_fill=(0, 0, 0, 255))
    saida = saida or Path(tempfile.mkstemp(suffix=".png")[1])
    final.save(saida)
    return saida


def _duracao_video(caminho: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(caminho)],
        capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["duration"])


def _foto_para_jpg(caminho: Path) -> Path:
    if caminho.suffix.lower() in {".heic", ".heif"}:
        import pillow_heif
        pillow_heif.register_heif_opener()
    img = ImageOps.exif_transpose(Image.open(caminho)).convert("RGB")
    # garante que cubra 1080x1920 com folga pro zoom
    img = ImageOps.fit(img, (W * 2, H * 2), Image.LANCZOS)
    out = Path(tempfile.mkstemp(suffix=".jpg")[1])
    img.save(out, quality=92)
    return out


def montar_reel(take: Path, frase: str, saida: Path, fonte: str = "figtree",
                estilo: str = "contorno") -> float:
    """Gera o vídeo final. Retorna a duração em segundos."""
    take = Path(take)
    png = imagem_texto(frase, fonte, estilo=estilo)
    ext = take.suffix.lower()
    cover = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1"

    if ext in EXT_VIDEO:
        total = _duracao_video(take)
        dur = min(DURACAO_MAX, total)
        inicio = random.uniform(0, max(0.0, total - dur))
        entrada = ["-ss", f"{inicio:.2f}", "-t", f"{dur:.2f}", "-i", str(take)]
        filtro_fundo = f"[0:v]{cover},fps={FPS}[bg]"
    elif ext in EXT_FOTO:
        dur = DURACAO_FOTO
        jpg = _foto_para_jpg(take)
        frames = int(dur * FPS)
        entrada = ["-loop", "1", "-t", f"{dur:.2f}", "-i", str(jpg)]
        # zoom lento (Ken Burns)
        filtro_fundo = (f"[0:v]zoompan=z='1+0.12*on/{frames}':x='iw/2-(iw/zoom/2)':"
                        f"y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},setsar=1[bg]")
    else:
        raise ValueError(f"Formato não suportado: {take.name}")

    cmd = ["ffmpeg", "-y", "-loglevel", "error", *entrada, "-i", str(png),
           "-f", "lavfi", "-t", f"{dur:.2f}", "-i", "anullsrc=r=44100:cl=stereo",
           "-filter_complex", f"{filtro_fundo};[bg][1:v]overlay=0:0,format=yuv420p[v]",
           "-map", "[v]", "-map", "2:a", "-t", f"{dur:.2f}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-profile:v", "high",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(saida)]
    subprocess.run(cmd, check=True)
    return dur

def montar_montagem(takes: list[Path], frase: str, saida: Path, fonte: str = "figtree",
                    estilo: str = "contorno", corte: float = 1.0) -> float:
    """Gera um Reel com vários mini takes de ~1 s em sequência, com a frase por cima."""
    png = imagem_texto(frase, fonte, estilo=estilo)
    cover = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1"
    entradas, filtros, rotulos = [], [], []
    dur = 0.0
    for take in takes:
        take = Path(take)
        ext = take.suffix.lower()
        if ext in EXT_VIDEO:
            total = _duracao_video(take)
            d = min(corte, total)
            inicio = random.uniform(0, max(0.0, total - d))
            entradas += ["-ss", f"{inicio:.2f}", "-t", f"{d:.2f}", "-i", str(take)]
        elif ext in EXT_FOTO:
            d = corte
            entradas += ["-loop", "1", "-t", f"{d:.2f}", "-i", str(_foto_para_jpg(take))]
        else:
            continue
        n = len(rotulos)
        filtros.append(f"[{n}:v]{cover},fps={FPS},trim=duration={d:.2f},setpts=PTS-STARTPTS[c{n}]")
        rotulos.append(f"[c{n}]")
        dur += d
    if not rotulos:
        raise ValueError("Nenhum take válido para a montagem.")
    k = len(rotulos)
    filtro = ";".join(filtros) + f";{''.join(rotulos)}concat=n={k}:v=1:a=0[bg]"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *entradas, "-i", str(png),
           "-f", "lavfi", "-t", f"{dur:.2f}", "-i", "anullsrc=r=44100:cl=stereo",
           "-filter_complex", f"{filtro};[bg][{k}:v]overlay=0:0,format=yuv420p[v]",
           "-map", "[v]", "-map", f"{k + 1}:a", "-t", f"{dur:.2f}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-profile:v", "high",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(saida)]
    subprocess.run(cmd, check=True)
    return dur
