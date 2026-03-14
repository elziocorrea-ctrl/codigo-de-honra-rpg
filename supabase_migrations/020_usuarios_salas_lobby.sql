-- Usuários com autenticação básica (login/senha) para o Código de Honra RPG
create table if not exists public.usuarios (
  id uuid primary key default gen_random_uuid(),
  id_jogador integer unique not null,
  nome text not null,
  senha_hash text not null,
  xp integer default 100,
  moedas numeric default 500,
  assinatura text default 'Gratuito'
);

-- Lobby de audiências com papéis
create table if not exists public.salas_lobby (
  id uuid primary key default gen_random_uuid(),
  codigo_acesso text unique not null,
  created_by integer,
  criado_em timestamptz default now(),
  juiz_id integer,
  advogado_id integer,
  reu_id integer
);

