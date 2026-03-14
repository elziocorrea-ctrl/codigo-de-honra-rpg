-- Módulo JEC (Lei 9.099/95): valor da causa, advogado e atermação
-- Execute após 007_ritos_prazos_auditoria.sql

alter table public.processos add column if not exists id_advogado_vinculado integer;
alter table public.processos add column if not exists valor_causa_original numeric;
alter table public.processos add column if not exists renuncia_excedente boolean default false;
alter table public.processos add column if not exists aterma_relato text;

