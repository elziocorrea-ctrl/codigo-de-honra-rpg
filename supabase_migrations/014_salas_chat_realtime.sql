-- Salas + Chat (quase real-time) via polling/autorefresh no Streamlit
-- Execute após 013_jec_atermacao_valor_advogado.sql

create table if not exists public.salas (
  code text primary key,
  created_by integer,
  created_at timestamptz default now()
);

alter table public.processos add column if not exists sala_code text;

create table if not exists public.chat_mensagens (
  id uuid primary key default gen_random_uuid(),
  sala_code text,
  processo_id uuid,
  sender_id integer,
  sender_nome text,
  mensagem text,
  created_at timestamptz default now()
);

create index if not exists chat_mensagens_sala_created_at_idx
  on public.chat_mensagens (sala_code, created_at);

