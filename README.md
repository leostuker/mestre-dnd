# Mestre D&D 2024

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-compose.yaml-2496ED?logo=docker&logoColor=white)

Aplicação web para jogar D&D 2024 (SRD 5.2) em modo solo com narração pela API do Google Gemini, estado determinístico salvo no PostgreSQL e grid tático automático em combates com 4 ou mais combatentes.

As regras mecânicas, rolagens, condições, checkpoints de turno e memória da campanha rodam no backend (`backend/`), evitando que a IA altere pontos de vida, recursos ou posições sem passar pelas ferramentas do sistema. Também há suporte opcional a transcrição e narração de áudio (`backend/audio.py`) usando `edge-tts` ou um endpoint TTS externo em GPU.

## Sumário

- [Pré-requisitos](#pré-requisitos)
- [Instalação e execução](#instalação-e-execução)
- [Uso](#uso)
- [Testes](#testes)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Licença do conteúdo de regras](#licença-do-conteúdo-de-regras)

## Pré-requisitos

- Docker e Docker Compose
- Chave da API do Google Gemini (`GEMINI_API_KEY`)
- Opcional: servidor TTS local acessível por `TTS_GPU_URL`

Variáveis de ambiente em `.env.example`:

| Variável | Padrão | Descrição |
|---|---|---|
| `DB_HOST` | `postgres` | Host do PostgreSQL |
| `DB_PORT` | `5432` | Porta do PostgreSQL |
| `DB_USER` | `mestre_dnd` | Usuário do banco |
| `DB_PASS` | `troque_esta_senha` | Senha do banco |
| `DB_NAME` | `mestre_dnd` | Nome do banco |
| `API_PORT` | `8000` | Porta exposta da API |
| `GEMINI_API_KEY` | — | Chave da Gemini API (obrigatória) |
| `GEMINI_MODEL` | `gemini-4-hydrogen` | Modelo principal de narração |
| `GEMINI_DECISION_MODEL` | `gemini-decision-2` | Modelo roteador de decisões |
| `USAR_ROTEADOR_DECISION` | `true` | Ativa ou desativa o roteador |
| `GEMINI_THINKING_LEVEL` | `low` | Nível de raciocínio do modelo |
| `PROVEDOR_IA` | `gemini` | Provedor de IA configurado |
| `TTS_GPU_URL` | `http://192.168.0.115:18766/gerar-bytes` | Endpoint externo de TTS em GPU |
| `TTS_GPU_VOZ` | `Ige Behringer` | Voz enviada ao serviço TTS |
| `TTS_GPU_VELOCIDADE` | `1.5` | Velocidade da narração |

## Instalação e execução

1. Clone o repositório e prepare o `.env`:

```bash
git clone https://github.com/leostuker/mestre-dnd.git
cd mestre-dnd
cp .env.example .env
```

2. Preencha `GEMINI_API_KEY` e altere `DB_PASS` no `.env`.

3. Suba os containers:

```bash
docker compose up -d --build
```

No Dockhand, também é possível criar uma stack apontando direto para este repositório (`compose.yaml`) e preencher as variáveis de ambiente acima. O endpoint `/health` valida a conexão com o PostgreSQL e as tabelas de `backend/schema.sql` são criadas automaticamente na inicialização.

Acesse `http://localhost:8000`.

## Uso

Pelo navegador (`/` para o lobby de campanhas e `/mesa/{id_campanha}` para a mesa de jogo) é possível criar campanhas, gerar ideias com IA, editar ficha, rolar dados, mover peças no grid, voltar turnos por checkpoint e interagir por texto ou áudio.

Principais rotas de `backend/main.py`:

| Método | Rota | Descrição |
|---|---|---|
| `GET` | `/health` | Verifica disponibilidade da API e banco |
| `GET` | `/api/campanhas` | Lista campanhas salvas |
| `POST` | `/api/campanhas` | Cria uma nova campanha |
| `POST` | `/api/campanhas/gerar-ideia` | Gera gancho de campanha com IA |
| `GET` | `/api/campanhas/{id_campanha}` | Retorna estado completo da campanha |
| `DELETE` | `/api/campanhas/{id_campanha}` | Exclui uma campanha |
| `PUT` | `/api/campanhas/{id_campanha}/personagem` | Atualiza ficha do personagem |
| `POST` | `/api/campanhas/{id_campanha}/rolar` | Executa rolagem determinística |
| `POST` | `/api/campanhas/{id_campanha}/acao` | Processa ação do jogador no turno |
| `POST` | `/api/campanhas/{id_campanha}/combate/mover` | Move combatente no grid tático |
| `POST` | `/api/campanhas/{id_campanha}/voltar` | Restaura checkpoint de turno anterior |
| `GET` | `/api/srd` | Consulta dados locais do SRD 5.2 |
| `POST` | `/api/audio/transcrever` | Transcreve áudio enviado pelo microfone |
| `POST` | `/api/audio/narrar` | Gera áudio de narração |

## Testes

```bash
pytest -v
```

A suíte em `tests/` cobre regras (`test_regras.py`), combate em grid (`test_combate_grid.py`), ferramentas (`test_ferramentas.py`), decisor (`test_decisor.py`), SRD (`test_srd.py`), checkpoints e erros (`test_checkpoints_e_erros.py`) e áudio/campanha (`test_audio_e_campanha.py`).

## Estrutura do projeto

```text
mestre-dnd/
├── backend/
│   ├── main.py
│   ├── banco.py
│   ├── schema.sql
│   ├── regras.py
│   ├── combate.py
│   ├── decisor.py
│   ├── ferramentas.py
│   ├── checkpoints.py
│   ├── memoria.py
│   ├── srd.py
│   ├── audio.py
│   ├── ia/
│   └── requirements.txt
├── dados/
│   ├── LICENSE-SRD-CC-BY-4.0.txt
│   ├── importar_srd.py
│   └── srd_2024/
├── frontend/
│   ├── index.html
│   ├── mesa.html
│   └── static/
├── tests/
├── Dockerfile
├── compose.yaml
└── .env.example
```

## Licença do conteúdo de regras

Os dados em `dados/srd_2024/` são derivados do System Reference Document 5.2.1 (SRD 5.2) da Wizards of the Coast, sob licença CC-BY-4.0. O texto integral está em [dados/LICENSE-SRD-CC-BY-4.0.txt](dados/LICENSE-SRD-CC-BY-4.0.txt).
