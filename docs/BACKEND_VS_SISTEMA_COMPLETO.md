# Backend (API) vs Sistema completo — Código de Honra RPG

## Visão geral

| Versão | O que é | Onde está | Uso |
|--------|--------|-----------|-----|
| **Backend inicial (API)** | FastAPI que expõe endpoints para perfil, processos, abrir envelope, incidente, audiência e (opcional) andamentos. | `app.py` | Consumido pelo **frontend React (Lovable)** em `projeto-lovable/cursor-charm-layout`. Também serve a página HTML em `/`. |
| **Sistema completo** | Fluxo completo do jogo: motor de ritos, prazos 72h, PJe, timeline, sentenças, recursos, lobby de audiências, termo de conciliação, LGPD, etc. | `interface_pje.py` (Streamlit) + `pje_engine.py`, `motor_pje.py`, `visualizador_pje.py`, etc. | Acesso via **Streamlit**: `streamlit run interface_pje.py`. |

---

## O que a API (backend inicial) oferece hoje

- `GET /supabase/perfil/{id_jogador}` — perfil do jogador
- `POST /supabase/bootstrap/{id_jogador}` — criar perfil se não existir
- `GET /supabase/processos` — lista de processos do jogador
- `GET /supabase/processos/{processo_id}` — um processo por ID (detalhe)
- `GET /supabase/processos/{processo_id}/andamentos` — timeline do processo (movimentações)
- `POST /supabase/abrir-envelope` — abrir novo caso
- `POST /supabase/incidente-falsidade` — arguir falsidade em prova
- `POST /supabase/audiencia` — enviar pergunta na audiência
- `GET /health` — saúde da API
- `GET /pje` — visualizador PJe em HTML (usa último processo do jogador 6224)

O frontend React usa esses endpoints para exibir perfil, lista de processos, abrir envelope, arguir falsidade e chat de audiência. Com o endpoint de andamentos, a timeline do processo pode ser exibida no React.

---

## O que só o sistema completo (Streamlit) tem

- Motor de ritos (Cível, Criminal, JEC, JECrim) e fases
- Prazos 72h e preclusão
- Protocolo de petição inicial, contestação, sentença, recursos
- Termo de conciliação e homologação de acordos
- Lobby de audiências e salas multiplayer
- Upload de documentos, selo de autenticidade, LGPD
- Integração com templates (sentença, certidão de trânsito, etc.)
- KPIs de auditoria e diagnóstico completo

Para usar tudo isso, rode: `streamlit run interface_pje.py`.

---

## Evolução: levar mais do sistema completo para a API

Para o React se aproximar do jogo completo, é possível ir expondo no `app.py` mais funções do `pje_engine.py` e do fluxo do Streamlit, por exemplo:

- Endpoints para protocolo de petição inicial e contestação
- Consulta de prazos e preclusão
- Termo de audiência e homologação de acordo
- Listagem de movimentações já está disponível em `GET /supabase/processos/{id}/andamentos`

As migrations do Supabase (`supabase_migrations/`) e o `.env` (SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY) são compartilhados entre a API e o Streamlit.
