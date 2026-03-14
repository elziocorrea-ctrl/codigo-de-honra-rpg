"""
Motor Financeiro (REGRAS_MESTRE item 4):
- Recebe o valor de um processo ganho.
- Calcula o Split de Honorários: 70% Advogado, 15% Juiz, 15% Promotor.
- Atualiza automaticamente honorarios_moedas na tabela perfis do Supabase.
"""
from typing import Any, Dict

ID_COLUNA_JOGADOR = "id_jogador"


def calcular_sucumbencia(valor_processo: float) -> Dict[str, float]:
    """
    Calcula o Split de Honorários 70/15/15.
    - 70% para o Advogado (vencedor)
    - 15% para o Juiz
    - 15% para o Promotor/Defensor
    """
    advogado = round(valor_processo * 0.70, 2)
    juiz = round(valor_processo * 0.15, 2)
    promotor = round(valor_processo * 0.15, 2)
    return {
        "total": round(valor_processo, 2),
        "advogado": advogado,
        "juiz": juiz,
        "promotor": promotor,
    }


def atualizar_honorarios(
    id_usuario: int,
    ganho_advogado: float,
    client: Any,
) -> float:
    """
    Atualiza honorarios_moedas no Supabase somando a parte do Advogado (70%).
    Valor negativo em ganho_advogado = multa (ex: -100).
    Retorna o novo saldo.
    """

    resp = (
        client.table("perfis")
        .select("honorarios_moedas")
        .eq(ID_COLUNA_JOGADOR, id_usuario)
        .execute()
    )

    if not resp.data:
        raise RuntimeError(
            f"Usuário com id {id_usuario} não encontrado ao atualizar honorários."
        )

    atual = float(resp.data[0].get("honorarios_moedas", 0) or 0)
    novo_saldo = round(atual + ganho_advogado, 2)

    client.table("perfis").update({"honorarios_moedas": novo_saldo}).eq(
        ID_COLUNA_JOGADOR, id_usuario
    ).execute()

    sinal = "+" if ganho_advogado >= 0 else ""
    print(f"Honorários atualizados: {atual} -> {novo_saldo} ({sinal}{ganho_advogado})")
    return novo_saldo
