"""
Motor PJe (workflow) — baseado no REGRAS_MESTRE.md.

Responsável por:
- Distribuir um processo por sorteio (papéis e dono_da_vez)
- Criar timeline de andamentos (tabela public.andamentos)
"""

from __future__ import annotations

import random
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

from gerar_caso import get_supabase_client


STATUS_AGUARDANDO_PETICAO_INICIAL = "Aguardando Petição Inicial"


def _agora_iso() -> str:
    # Usa fuso aproximado de Cuiabá (UTC-4) para carimbo visual
    return datetime.now(timezone(timedelta(hours=-4))).isoformat()


def _gerar_numero_processo(id_iniciador: int) -> str:
    """
    Formato simples: 0006224-2026.MT
    (não é CNJ; é um identificador de gameplay)
    """
    ano = datetime.now(timezone.utc).year
    return f"{id_iniciador:07d}-{ano}.MT"


def _listar_usuarios_ativos(client: Any) -> List[int]:
    """
    Usuários ativos = perfis existentes no Supabase (id_jogador).
    """
    resp = client.table("perfis").select("id_jogador").execute()
    ids = []
    for row in resp.data or []:
        v = row.get("id_jogador")
        if v is not None:
            ids.append(int(v))
    return sorted(set(ids))


def distribuir_processo(
    id_iniciador: int = 6224,
    valor_causa: float = 1000.0,
    caso_descricao: str = "Cobrança Indevida em Cuiabá",
) -> Dict[str, Any]:
    """
    Workflow:
    - Protocolo Inicial: gera numero_processo
    - Sorteio de papéis: advogado_autor, advogado_reu, juiz (NPCs se estiver sozinho)
    - Estado inicial: AGUARDANDO_INICIAL
    - Timeline: cria 1º andamento "Processo Distribuído por Sorteio" (Sistema)
    - Fila de tarefas: salva dono_da_vez (advogado_autor)
    - Persistência: salva o processo na tabela processos
    """
    client = get_supabase_client()

    usuarios = _listar_usuarios_ativos(client)
    if id_iniciador not in usuarios:
        # mantém fluxo simples: ainda permite distribuir, mas avisa pelo erro padrão do Supabase
        raise RuntimeError(f"id_iniciador={id_iniciador} não existe em public.perfis (id_jogador).")

    # Sorteio de papéis
    advogado_autor = id_iniciador

    outros = [u for u in usuarios if u != advogado_autor]
    if outros:
        advogado_reu = random.choice(outros)
    else:
        # NPC: usa id negativo para não conflitar com id_jogador real
        advogado_reu = -1

    # Juiz: tenta sortear outro usuário; se não houver, NPC
    candidatos_juiz = [u for u in usuarios if u not in (advogado_autor, advogado_reu)]
    juiz = random.choice(candidatos_juiz) if candidatos_juiz else -2

    numero_processo = _gerar_numero_processo(id_iniciador)
    dono_da_vez = advogado_autor

    processo: Dict[str, Any] = {
        "numero_processo": numero_processo,
        "status": STATUS_AGUARDANDO_PETICAO_INICIAL,
        "caso_descricao": caso_descricao,
        "valor_causa": valor_causa,
        "id_jogador": advogado_autor,  # compatível com queries atuais
        "id_autor": advogado_autor,
        "id_reu": advogado_reu,
        "id_juiz": juiz,
        "dono_da_vez": dono_da_vez,
    }

    # Insere processo
    resp_proc = client.table("processos").insert(processo).execute()
    if not resp_proc.data:
        raise RuntimeError("Falha ao inserir processo (sem retorno).")
    processo_salvo = resp_proc.data[0]
    processo_id = processo_salvo.get("id")
    if not processo_id:
        raise RuntimeError("Processo inserido sem campo 'id'.")

    # Primeiro andamento
    andamento = {
        "processo_id": processo_id,
        "data_hora": _agora_iso(),
        "movimentacao": "PROCESSO DISTRIBUÍDO POR SORTEIO",
        "responsavel": "Sistema",
    }
    client.table("andamentos").insert(andamento).execute()

    return {
        "processo": processo_salvo,
        "andamento_inicial": andamento,
        "papeis": {
            "advogado_autor": advogado_autor,
            "advogado_reu": advogado_reu,
            "juiz": juiz,
            "dono_da_vez": dono_da_vez,
        },
    }

