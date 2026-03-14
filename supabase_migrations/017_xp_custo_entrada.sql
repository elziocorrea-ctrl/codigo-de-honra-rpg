-- Custo de entrada em XP por processo

alter table public.processos add column if not exists xp_custo_entrada numeric;

