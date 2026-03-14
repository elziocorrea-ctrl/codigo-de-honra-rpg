-- Reincidência e Histórico Criminal
-- Execute após 014_salas_chat_realtime.sql

alter table public.perfis
  add column if not exists reu_reincidente boolean default false,
  add column if not exists ultimos_beneficios_9099 integer default 0;

