-- Corrige erro: record "new" has no field "sentenca_em"
-- (trigger no Supabase que referencia NEW.sentenca_em)
-- Execute no SQL Editor do Supabase: https://supabase.com/dashboard/project/_/sql

alter table public.processos add column if not exists sentenca_em timestamptz;
alter table public.processos add column if not exists honorarios_sentenca numeric;
alter table public.processos add column if not exists id_vencedor_sentenca integer;
