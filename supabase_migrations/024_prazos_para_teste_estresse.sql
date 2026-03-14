-- Colunas necessárias para o Motor de Prazos 72h e o teste de estresse (test_estresse_prazos.py)
-- Execute no SQL Editor do Supabase se aparecer "column prazo_dono_vez_inicio does not exist"

alter table public.processos add column if not exists prazo_dono_vez_inicio timestamptz;
alter table public.processos add column if not exists decurso_prazo_aplicado boolean default false;
