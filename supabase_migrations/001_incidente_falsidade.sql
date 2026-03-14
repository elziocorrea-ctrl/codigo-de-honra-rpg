-- Colunas para Incidente de Falsidade (processos)
-- Execute no SQL Editor do Supabase se a tabela processos ainda não tiver essas colunas

alter table public.processos
add column if not exists incidente_arguido boolean default false;

alter table public.processos
add column if not exists incidente_resultado text;

alter table public.processos
add column if not exists incidente_indice_carta integer;
