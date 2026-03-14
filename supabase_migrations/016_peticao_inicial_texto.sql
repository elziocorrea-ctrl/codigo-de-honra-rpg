-- Coluna para armazenar a Petição Inicial (texto integral) no processo

alter table public.processos add column if not exists peticao_inicial text;

