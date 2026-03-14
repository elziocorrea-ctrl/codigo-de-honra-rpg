-- Motor de Prazos (72h) — marcação de decurso/preclusão
-- Execute após 007_ritos_prazos_auditoria.sql

alter table public.processos
  add column if not exists decurso_prazo_aplicado boolean default false;

