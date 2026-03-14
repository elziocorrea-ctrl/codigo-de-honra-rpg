-- Tipo de assinatura: 'Gratuito' ou 'OAB Gold'

alter table public.perfis
  add column if not exists tipo_assinatura text default 'Gratuito';

