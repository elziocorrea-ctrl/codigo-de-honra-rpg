-- Tabelas base para o Código de Honra RPG
-- Execute no SQL Editor do Supabase antes de usar o painel

-- Perfis dos jogadores (necessário para /supabase/perfil, abrir-envelope, etc.)
create table if not exists public.perfis (
  id uuid primary key default gen_random_uuid(),
  id_jogador integer unique,
  nome_completo text,
  cargo text,
  honorarios_moedas numeric default 500,
  xp_total integer default 0
);

-- Processos (casos jurídicos)
create table if not exists public.processos (
  id uuid primary key default gen_random_uuid(),
  id_jogador integer,
  caso_descricao text,
  valor_causa numeric,
  cartas_de_prova jsonb,
  tem_carta_armadilha boolean default false,
  sucumbencia_total numeric,
  sucumbencia_advogado numeric,
  sucumbencia_juiz numeric,
  sucumbencia_promotor numeric,
  saldo_moedas_antes numeric,
  saldo_moedas_depois numeric,
  venceu boolean default true,
  status text default 'aberto'
);

-- Remover FK se perfis(id_jogador) puder não existir ainda
-- alter table public.processos drop constraint if exists processos_id_jogador_fkey;
