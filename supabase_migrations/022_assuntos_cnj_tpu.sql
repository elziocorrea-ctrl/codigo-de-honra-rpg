-- Classificação do assunto (TPU/CNJ) no processo
alter table public.processos add column if not exists assunto_cnj_codigo integer;
alter table public.processos add column if not exists assunto_cnj_texto text;
alter table public.processos add column if not exists assunto_ramo text;
alter table public.processos add column if not exists assunto_area text;
