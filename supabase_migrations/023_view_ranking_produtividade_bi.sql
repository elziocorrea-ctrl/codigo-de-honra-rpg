-- View de Ranking de Produtividade (Metas CNJ) — relatório dinâmico atualizado a cada sentença/acordo
-- Base: perfis (por id_jogador) e processos (id_autor, id_reu, id_juiz, id_vencedor_sentenca, sentenca_em)

-- Colunas em perfis (se ainda não existirem)
alter table public.perfis add column if not exists acoes_concluidas integer default 0;
alter table public.perfis add column if not exists is_master_conciliador boolean default false;

-- Colunas opcionais em processos para métricas CNJ (se ainda não existirem)
alter table public.processos add column if not exists data_inicio timestamptz;
alter table public.processos add column if not exists data_conclusao timestamptz;
alter table public.processos add column if not exists score_autenticidade numeric;

create or replace view public.ranking_produtividade_bi as
select
    p.id_jogador as id,
    coalesce(p.nome_completo, 'Jogador ' || p.id_jogador::text) as nome,
    coalesce(p.cargo, 'Estagiário') as cargo,
    coalesce(p.xp_total, 0)::int as xp_total,
    coalesce(p.honorarios_moedas, 0)::numeric as saldo,
    round(avg(case
        when pr.data_conclusao is not null and pr.data_inicio is not null
        then extract(epoch from (pr.data_conclusao - pr.data_inicio)) / 3600
        else null
    end)::numeric, 2) as media_horas_conclusao,
    (count(*) filter (where pr.id_vencedor_sentenca = p.id_jogador) * 100.0 / nullif(count(pr.id), 0))::numeric as taxa_assertividade,
    round(avg(pr.score_autenticidade)::numeric, 2) as media_autenticidade,
    coalesce(p.acoes_concluidas, 0)::int as bagagem_processual,
    case when coalesce(p.is_master_conciliador, false) then '⭐ Mestre' else 'Iniciante' end as selo_conciliacao
from public.perfis p
left join public.processos pr
    on pr.id_vencedor_sentenca = p.id_jogador
    or pr.id_juiz = p.id_jogador
    or pr.id_autor = p.id_jogador
where p.id_jogador is not null
group by p.id_jogador, p.nome_completo, p.cargo, p.xp_total, p.honorarios_moedas, p.acoes_concluidas, p.is_master_conciliador
order by p.xp_total desc nulls last;
