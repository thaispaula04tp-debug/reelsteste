# Robô de Reels de teste

Todo dia, por volta das 5h da manhã (horário de Brasília), o robô:

1. pega takes (vídeos ou fotos) da pasta **Takes** do Drive, sempre os menos usados;
2. cria frases novas a partir dos prints da pasta **Inspirações** (ou usa o `frases_banco.txt`);
3. monta vídeos verticais de até 7 s com a frase em cima;
4. salva tudo em **Reels Prontos/AAAA-MM-DD/** no Drive.

Você só baixa, coloca a música em alta no Instagram e posta.

## Pastas no Drive (dentro da pasta principal)

| Pasta | O que vai nela |
|---|---|
| `Takes` | seus vídeos e fotos, sem organizar nada (pode ter subpastas) |
| `Inspirações` | prints de frases que você curtiu (ou arquivos .txt com frases) |
| `Reels Prontos` | o robô cria e coloca os vídeos aqui |

Se alguma não existir, o robô cria. O arquivo `_estado_robo.json` é a memória do robô (o que já usou). Não apague.

## Configuração (uma vez só)

### 1. Google Cloud: criar o acesso ao Drive
1. Entre em https://console.cloud.google.com e crie um projeto (ex.: `robo-reels`).
2. **APIs e serviços → Biblioteca** → procure **Google Drive API** → **Ativar**.
3. **APIs e serviços → Tela de consentimento OAuth** (ou "Google Auth Platform"):
   tipo **Externo**, nome `Robo Reels` e o seu e-mail. Salve.
   Em **Público-alvo**, clique em **Publicar app** (em produção). Se ficar em "Teste", o acesso expira a cada 7 dias.
4. **Credenciais → Criar credenciais → ID do cliente OAuth**, tipo **App para computador**. Guarde o **ID do cliente** e a **Chave secreta do cliente**.

### 2. GitHub: segredos e variáveis
No repositório: **Settings → Secrets and variables → Actions**.

Aba **Secrets**:
- `GOOGLE_CLIENT_ID`: o ID do cliente
- `GOOGLE_CLIENT_SECRET`: a chave secreta do cliente
- `ANTHROPIC_API_KEY` (opcional): chave da console.anthropic.com, para gerar frases novas com IA

Aba **Variables**:
- `PASTA_RAIZ_ID` = o código da pasta principal do Drive (o trecho do link depois de `folders/` e antes do `?`)
- `QTD_VIDEOS` = `5` (quantos vídeos por dia)
- `ESTILO_TEXTO` = `contorno` ou `branco` (opcional)

### 3. Conectar o Google (pelo celular mesmo)
1. Aba **Actions** → **1 - Conectar Google (gerar link)** → **Run workflow**. Abra a execução e clique no link que aparece no resumo.
2. Entre com sua conta Google. Se aparecer "O Google não verificou este app", toque em **Avançado → Acessar Robo Reels** (o app é seu). Autorize.
3. Vai abrir uma página de erro (localhost). **É normal.** Copie o endereço inteiro da barra.
4. **Actions** → **2 - Conectar Google (colar endereço)** → **Run workflow** → cole o endereço → rodar (em até 5 minutos).

### 4. Testar
**Actions** → **Gerar Reels do dia** → **Run workflow** (escolha a quantidade). Em poucos minutos os vídeos aparecem no Drive.

## Ajustes
- Quem você é e o tom das frases: edite `perfil.txt`.
- Frases reserva: `frases_banco.txt` (uma por bloco, `\n` quebra a linha).
- Horário: o `cron` em `.github/workflows/gerar-reels.yml` (está em UTC, 3 h a mais que Brasília).
