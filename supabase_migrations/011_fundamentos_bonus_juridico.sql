-- Fundamentos confirmados + Bônus Jurídico no encerramento
-- Execute após 007_ritos_prazos_auditoria.sql (e antes/independente do restante)

alter table public.processos add column if not exists fundamentos_confirmados boolean default false;
alter table public.processos add column if not exists fundamento_ultimo_artigo text;
alter table public.processos add column if not exists fundamento_confirmado_em timestamptz;
alter table public.processos add column if not exists fundamento_confirmado_por integer;
alter table public.processos add column if not exists bonus_juridico_aplicado boolean default false;

