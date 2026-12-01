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
- Entre 10 e 40 palavras. Dá pra ler em 5 segundos.
- Primeira pessoa, sem hashtag. Emoji só se os prints usarem.
- Temas: maternidade, se cuidar, treinar cedo, rotina, cansaço, disciplina do jeito que dá.
- Pode usar quebra de linha (\\n) como nos prints.

Objetivo de cada frase (o mais importante de tudo):
- A mulher que lê tem que pensar "caraca, isso sou eu" ou "isso é pra mim".
- Fale de situações bem específicas e reconhecíveis da rotina de mãe, aquilo que muita mulher vive e ninguém fala em voz alta.
- Retrate a cena ou o pensamento; não dê lição nem moral da história.

Como ela escreve:
- Igual a uma mãe de verdade digitando no celular, não igual a coach, post de marca ou IA.
  Copie o JEITO de escrever dos prints: vocabulário, gírias, pontuação, minúsculas, ritmo.
- Português falado: "tô", "pra", "né", "tipo", "aí", "a gente", "gente", "real".
- Detalhe concreto do dia vale mais que frase bonita
  (ex. de registro: "5h da manhã, café frio e o pequeno agarrado na minha perna").
- Pode ter humor, autoironia, cansaço de verdade, frase meio torta.
- NÃO use: frase de efeito redondinha; antítese tipo "não é X, é Y" ou "eu não espero X, eu Y";
  palavras como jornada, propósito, processo, versão de mim, lembrete, permita-se, você merece;
  conselho pro leitor no imperativo; tom de palestra ou autoajuda.
- Teste: se a frase cabe numa caneca ou num quadro motivacional, reescreva.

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
