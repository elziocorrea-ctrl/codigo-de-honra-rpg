-- Workflow PJe: número do processo, dono da vez, e timeline de andamentos
-- Execute no SQL Editor do Supabase

-- Campos de workflow em processos
alter table public.processos add column if not exists numero_processo text;
alter table public.processos add column if not exists dono_da_vez integer;

-- Papéis do workflow (se sua tabela processos já tiver essas colunas, o IF NOT EXISTS evita erro)
alter table public.processos add column if not exists id_autor integer;
alter table public.processos add column if not exists id_reu integer;
alter table public.processos add column if not exists id_juiz integer;

-- Timeline PJe
create table if not exists public.andamentos (
  id uuid primary key default gen_random_uuid(),
  processo_id uuid not null,
  data_hora timestamptz not null default now(),
  movimentacao text not null,
  responsavel text not null
);

create index if not exists andamentos_processo_id_idx on public.andamentos (processo_id);

