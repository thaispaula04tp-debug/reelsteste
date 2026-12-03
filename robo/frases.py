"""Cria frases novas a partir dos prints da pasta Inspirações (via Claude API).

Sem ANTHROPIC_API_KEY, usa o banco fixo em frases_banco.txt.
"""
import base64
import io
import json
import os
import random
from pathlib import Path

from PIL import Image, ImageOps

RAIZ = Path(__file__).resolve().parent.parent
MODELO = "claude-opus-5-5"

INSTRUCOES = """Você escreve as frases que aparecem em cima dos Reels curtos (até 7 s) de uma criadora de conteúdo brasileira.

Quem ela é:
{perfil}

Formato das frases:
- Texto curto que aparece inteiro na tela, por cima de um vídeo dela treinando, com o filho ou na rotina.
- Entre 10 e 30 palavras, numa frase corrida só (sem quebra de linha).

JEITO DE ESCREVER (o mais importante: NÃO pode ter cara de IA):
- Escreva como uma mãe digitando no celular: quase tudo minúsculo, "vc", "pq", "hj", "tô", "né", "viu", "kkkk", "amiga".
- Pontuação solta: vírgula ou reticências no lugar de ponto, pode terminar sem ponto final.
- Nada de frase de efeito, antítese pronta ("não é X, é Y"), duas partes simétricas ou arremate bonito no final.
- Use detalhe concreto e real da rotina (calça jeans guardada, roupa larga e preta, foto que parou de tirar, garrafinha de água do lado da bike, bebê que pode acordar) em vez de ideia abstrata.
- Pode ser meio confissão, como quem conta pra amiga. No máximo 1 emoji, e só às vezes.

Objetivo: a mãe que lê pensa "caraca, isso sou eu", comenta, salva ou manda pra amiga.

Linha principal: DOR e IDENTIFICAÇÃO. Varie entre:
  1. Dor: vergonha, julgamento ("nossa vc mudou né"), não se reconhecer, culpa de tirar tempo pra si, se esconder.
  2. Identificação com convite: "quem tá comigo nessa?", "alguém mais?", "comenta 'eu'".
  3. Encorajamento de igual pra igual: ela admite que também acha que não vai dar conta e fala que a leitora consegue.
  4. Às vezes (no máximo 1 a cada 4) o tom dos prints de inspiração, mas sempre nesse jeito de escrever.

Frases aprovadas por ela, para seguir o tom (não repita, crie novas na mesma linha):
{aprovadas}

Os prints são referência de estilo e de tema. Não copie nem parafraseie de perto nenhuma frase dos prints: escreva frases originais, com a realidade dela.
Não repita nenhuma destas frases já usadas:
{usadas}

Escreva {n} frases diferentes entre si."""


def _imagem_b64(caminho: Path) -> str:
    if caminho.suffix.lower() in {".heic", ".heif"}:
        import pillow_heif
        pillow_heif.register_heif_opener()
    img = ImageOps.exif_transpose(Image.open(caminho)).convert("RGB")
    img.thumbnail((1000, 1600))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return base64.standard_b64encode(buf.getvalue()).decode()


def gerar_com_ia(n: int, inspiracoes: list[Path], textos_extra: list[str], usadas: list[str]) -> list[str]:
    import anthropic

    perfil = (RAIZ / "perfil.txt").read_text(encoding="utf-8").strip()
    conteudo = []
    for img in inspiracoes[:12]:
        conteudo.append({"type": "image", "source": {
            "type": "base64", "media_type": "image/jpeg", "data": _imagem_b64(img)}})
    if textos_extra:
        conteudo.append({"type": "text", "text": "Frases de inspiração em texto:\n" + "\n---\n".join(textos_extra)})
    aprovadas = "\n".join(f"- {a}" for a in _banco()) or "(nenhuma)"
    conteudo.append({"type": "text", "text": INSTRUCOES.format(
        perfil=perfil, n=n, aprovadas=aprovadas, usadas="\n".join(f"- {u}" for u in usadas[-150:]) or "(nenhuma ainda)")})

    client = anthropic.Anthropic()
    resp = client.beta.messages.create(
        model=MODELO,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={
            "effort": "medium",
            "format": {"type": "json_schema", "schema": {
                "type": "object",
                "properties": {"frases": {"type": "array", "items": {"type": "string"}}},
                "required": ["frases"],
                "additionalProperties": False,
            }},
        },
        messages=[{"role": "user", "content": conteudo}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("A IA recusou gerar as frases.")
    texto = next(b.text for b in resp.content if b.type == "text")
    frases = [f.strip() for f in json.loads(texto)["frases"] if f.strip()]
    return frases[:n]


def _banco() -> list[str]:
    blocos = (RAIZ / "frases_banco.txt").read_text(encoding="utf-8").split("\n\n")
    linhas = ["\n".join(l for l in b.strip().splitlines() if not l.startswith("#")) for b in blocos]
    return [l.strip().replace("\\n", "\n") for l in linhas if l.strip()]


def do_banco(n: int, usadas: list[str]) -> list[str]:
    banco = _banco()
    novas = [b for b in banco if b not in usadas]
    if len(novas) < n:            # acabou o banco: recomeça
        novas = banco
    random.shuffle(novas)
    return novas[:n]


def obter_frases(n: int, inspiracoes: list[Path], textos_extra: list[str], usadas: list[str]) -> list[str]:
    """Mistura: metade das frases vem do banco aprovado, metade é criada pela IA."""
    qtd_banco = (n + 1) // 2 if os.environ.get("ANTHROPIC_API_KEY") else n
    frases = do_banco(qtd_banco, usadas)
    falta = n - len(frases)
    if falta > 0:
        try:
            frases += gerar_com_ia(falta, inspiracoes, textos_extra, usadas + frases)
        except Exception as e:  # nunca deixa o dia sem vídeo
            print(f"[aviso] IA falhou ({e}); usando só o banco de frases.")
    if len(frases) < n:
        frases += do_banco(n - len(frases), usadas + frases)
    random.shuffle(frases)
    return frases[:n]
