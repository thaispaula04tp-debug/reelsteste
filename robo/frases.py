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
- Entre 8 e 40 palavras.
- Pode usar quebra de linha (\n), CAIXA ALTA pra ênfase, "kkkkk", "amg", "pq", "tô", reticências, aspas e no máximo 1 emoji (tipo ✨ ❤️ 🤭).

Objetivo: a mulher que lê pensa "caraca, isso sou eu" ou "isso é pra mim" e dá vontade de mandar pra amiga.

Tom (igual aos prints de inspiração: estude COMO eles escrevem):
- Mãe que treina e se cuida, com autoestima alta e um pouco de deboche. Confiante, nunca coitadinha.
- Varie entre estes jeitos, que são os que mais aparecem nos prints:
  1. Respondendo o julgamento: começa com algo que falam de mãe ("dizem que...", "sua maternidade é tão leve", "mãe não pode...") e vira com deboche ou firmeza.
  2. Autoestima com humor: se gabar sem vergonha da própria evolução e rotina, com um arremate curto no final.
  3. Ironia de academia: transformar problema do dia a dia em treino, shape ou carga.
  4. Papo direto com a leitora: "você", de mulher pra mulher, sincero, sem cara de palestra.
- Escreva como gente fala no Instagram, não como texto bonito.
- Evite frase de caneca e antítese pronta ("não é X, é Y", "quando eu me cuido, cuido melhor de quem amo").

Os prints são só referência de estilo e de tema. Não copie nem parafraseie de perto nenhuma frase dos prints: escreva frases originais, com a realidade dela.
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
    conteudo.append({"type": "text", "text": INSTRUCOES.format(
        perfil=perfil, n=n, usadas="\n".join(f"- {u}" for u in usadas[-150:]) or "(nenhuma ainda)")})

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


def do_banco(n: int, usadas: list[str]) -> list[str]:
    banco = [b.strip().replace("\\n", "\n") for b in
             (RAIZ / "frases_banco.txt").read_text(encoding="utf-8").split("\n\n") if b.strip()]
    banco = [b for b in banco if not b.startswith("#")]
    novas = [b for b in banco if b not in usadas]
    if len(novas) < n:            # acabou o banco: recomeça
        novas = banco
    random.shuffle(novas)
    return novas[:n]


def obter_frases(n: int, inspiracoes: list[Path], textos_extra: list[str], usadas: list[str]) -> list[str]:
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            frases = gerar_com_ia(n, inspiracoes, textos_extra, usadas)
            if len(frases) >= n:
                return frases
            return frases + do_banco(n - len(frases), usadas + frases)
        except Exception as e:  # nunca deixa o dia sem vídeo
            print(f"[aviso] IA falhou ({e}); usando o banco de frases.")
    return do_banco(n, usadas)
