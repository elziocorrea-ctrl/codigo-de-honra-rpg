-- Motor de Recompensas e XP (petição fundamentada + level up)
-- Execute após 011_fundamentos_bonus_juridico.sql

alter table public.perfis add column if not exists limite_processos_simultaneos integer default 1;

alter table public.processos add column if not exists xp_peticao_fundamentada_aplicado boolean default false;

