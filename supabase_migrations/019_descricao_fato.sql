-- Resumo dos fatos do caso (exibido no Resumo do Caso da interface)
alter table public.processos add column if not exists descricao_fato text;
