-- Motor de Ritos, Prazos 72h e Auditoria
-- Execute após 006_pje_andamentos_workflow.sql

-- Processos: rito e prazo do dono da vez (72h preclusão)
alter table public.processos add column if not exists rito text default 'CIVEL';
alter table public.processos add column if not exists prazo_dono_vez_inicio timestamptz;

-- Perfis: evolução de carreira e Selo Mestre da Conciliação
alter table public.perfis add column if not exists acoes_concluidas integer default 0;
alter table public.perfis add column if not exists acordos_consecutivos integer default 0;

-- Andamentos: hash_md5 para selo digital (opcional)
alter table public.andamentos add column if not exists hash_md5 text;
