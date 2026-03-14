-- Termo de Audiência e Selo Mestre Conciliador
-- Execute após 007_ritos_prazos_auditoria.sql

alter table public.processos add column if not exists valor_acordo numeric;

alter table public.perfis add column if not exists is_master_conciliador boolean default false;
