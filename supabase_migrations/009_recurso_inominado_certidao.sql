-- Recurso Inominado (Art. 42 Lei 9.099/95) e Certidão de Trânsito em Julgado
-- Execute após 008_termo_acordo_master.sql

-- Sentença: data e valor para prazo/cálculo de recurso
alter table public.processos add column if not exists sentenca_em timestamptz;
alter table public.processos add column if not exists honorarios_sentenca numeric;
alter table public.processos add column if not exists id_vencedor_sentenca integer;

-- Recurso
alter table public.processos add column if not exists recurso_interposto boolean default false;
alter table public.processos add column if not exists recurso_deserto boolean default false;
alter table public.processos add column if not exists id_recorrente integer;
alter table public.processos add column if not exists pagamento_congelado boolean default false;

-- Certidão de Trânsito em Julgado
alter table public.processos add column if not exists certidao_transito_emitida boolean default false;
