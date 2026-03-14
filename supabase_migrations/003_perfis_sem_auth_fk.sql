-- Remove a FK perfis.id -> auth.users para permitir perfis sem autenticação
-- Necessário quando perfis é preenchido por script/API, não pelo Auth
-- Execute no SQL Editor do Supabase

alter table public.perfis drop constraint if exists perfis_id_fkey;
