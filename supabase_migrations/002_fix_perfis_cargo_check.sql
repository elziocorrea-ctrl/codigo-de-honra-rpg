-- Corrige a constraint perfis_cargo_check que impede inserir "Estagiário"
-- Execute no SQL Editor do Supabase se receber erro "violates check constraint perfis_cargo_check"

alter table public.perfis drop constraint if exists perfis_cargo_check;

alter table public.perfis add constraint perfis_cargo_check
  check (cargo in (
    'Estagiário', 'Júnior', 'Pleno', 'Sênior', 'Sócio',
    'Advogado', 'Juiz', 'Promotor', 'Estagiário (rebaixado)'
  ));
