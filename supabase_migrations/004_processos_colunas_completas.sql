-- Adiciona colunas necessárias em processos (abrir-envelope, incidente, audiência)
-- Execute no SQL Editor do Supabase se receber PGRST204 (coluna não encontrada)

alter table public.processos add column if not exists id_jogador integer;
alter table public.processos add column if not exists caso_descricao text;
alter table public.processos add column if not exists valor_causa numeric;
alter table public.processos add column if not exists cartas_de_prova jsonb;
alter table public.processos add column if not exists tem_carta_armadilha boolean default false;
alter table public.processos add column if not exists sucumbencia_total numeric;
alter table public.processos add column if not exists sucumbencia_advogado numeric;
alter table public.processos add column if not exists sucumbencia_juiz numeric;
alter table public.processos add column if not exists sucumbencia_promotor numeric;
alter table public.processos add column if not exists saldo_moedas_antes numeric;
alter table public.processos add column if not exists saldo_moedas_depois numeric;
alter table public.processos add column if not exists venceu boolean default true;
alter table public.processos add column if not exists status text default 'aberto';

-- Incidente de Falsidade
alter table public.processos add column if not exists incidente_arguido boolean default false;
alter table public.processos add column if not exists incidente_resultado text;
alter table public.processos add column if not exists incidente_indice_carta integer;
