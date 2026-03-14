# Código de Honra RPG

RPG jurídico com MongoDB, Supabase, mecânicas de jogo (XP, honorários), sucumbência 70/15/15, Incidente de Falsidade e audiência.

## Integração Tecnológica

| Componente | Descrição |
|------------|-----------|
| **Docker** | Ambiente isolado em containers: Mongo, API, setup-usuario |
| **Supabase** | Banco em nuvem: saldo (`honorarios_moedas`), processos, histórico, XP |

**Foco:** Estratégia de texto e provas documentais. Sem áudio, microfone ou processamento externo.

### Mecânicas

- **Cartas:** Sorteio aleatório de 3 cartas de prova documental (20% Carta Armadilha)
- **Economia:** Sucumbência 70/15/15 (Advogado/Juiz/Promotor)
- **Segurança:** Editor Anti-IA com travamento de colar (Ctrl+V bloqueado)

## Requisitos

- Docker e Docker Compose
- Conta Supabase
- Arquivo `.env` na raiz (copie de `.env.example`): `SUPABASE_URL`, `SUPABASE_KEY`, `SUPABASE_SERVICE_ROLE_KEY`

## Setup rápido

### 1. Supabase

No [Supabase Dashboard](https://supabase.com/dashboard) → SQL Editor, execute as migrations **nesta ordem**:

1. **`supabase_migrations/000_perfis_processos.sql`** – cria tabelas base  
2. **`supabase_migrations/002_fix_perfis_cargo_check.sql`** – libera cargos (Estagiário, etc.)  
3. **`supabase_migrations/003_perfis_sem_auth_fk.sql`** – remove FK para auth.users  
4. **`supabase_migrations/004_processos_colunas_completas.sql`** – colunas para envelope/incidente/audiência  
5. Se ao clicar em **Arguir** (Incidente de Falsidade) aparecer *record "new" has no field "sentenca_em"*, execute **`supabase_migrations/021_fix_trigger_sentenca_em.sql`** (adiciona a coluna que o trigger do Supabase espera).

### 2. Docker

```powershell
cd codigo-de-honra-rpg
docker compose up -d mongo api
docker compose run --rm setup-usuario
```

### 3. Painel

Acesse **http://localhost:8000/**

- Se o perfil Supabase não aparecer: abra `http://localhost:8000/supabase/diagnose?criar_perfil=true`  
- Depois recarregue o painel

## Comandos

| Comando | Descrição |
|--------|-----------|
| `docker compose up -d mongo api` | Sobe MongoDB e API |
| `docker compose run --rm setup-usuario` | Cria perfil no Mongo e Supabase |
| `docker compose run --rm setup-usuario python abrir_envelope.py` | Abre envelope via CLI |
| `docker compose run --rm setup-usuario python gameplay.py` | Roda uma rodada de gameplay (REGRAS_MESTRE) |

## Endpoints

- `GET /` – Painel HTML  
- `GET /docs` – Swagger UI (documentação da API)  
- `GET /supabase/diagnose?criar_perfil=true` – Diagnóstico e criação de perfil  
- `GET /supabase/perfil/{id_jogador}` – Perfil Supabase  
- `GET /supabase/processos` – Lista processos  
- `GET /supabase/processos/{processo_id}/andamentos` – Timeline (movimentações) do processo  
- `POST /supabase/abrir-envelope` – Abre novo caso  
- `POST /supabase/incidente-falsidade` – Arguir falsidade em prova  
- `POST /supabase/audiencia` – Enviar pergunta na audiência  

## Backend (API) vs sistema completo (Streamlit)

A API em `app.py` é uma **versão inicial** do sistema (perfil, processos, envelope, incidente, audiência, andamentos). O **sistema completo** (motor de ritos, prazos 72h, PJe, conciliação, etc.) está no Streamlit: `streamlit run interface_pje.py`. Detalhes em **[docs/BACKEND_VS_SISTEMA_COMPLETO.md](docs/BACKEND_VS_SISTEMA_COMPLETO.md)**.  
