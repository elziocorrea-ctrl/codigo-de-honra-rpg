"""
Incidente de Falsidade - REGRAS_MESTRE item 5:
- Se a prova contestada for a Carta Armadilha: declare falsidade,
  rebaixe cargo do culpado, transfira bônus XP para o acusador.
- Se a prova for legítima: multe o acusador por má-fé processual.
"""
from typing import Any, Dict, Optional

from gerar_caso import atualizar_saldo_moedas, get_supabase_client, ID_COLUNA_JOGADOR

BONUS_XP_ACUSADOR = 50
MULTA_MA_FE = 100


def _atualizar_xp(client, id_usuario: int, delta: int) -> int:
    """Incrementa xp_total do perfil no Supabase."""
    resp = (
        client.table("perfis")
        .select("xp_total")
        .eq(ID_COLUNA_JOGADOR, id_usuario)
        .execute()
    )
    if not resp.data:
        raise RuntimeError(f"Usuário {id_usuario} não encontrado.")
    atual = int(resp.data[0].get("xp_total", 0) or 0)
    novo = max(0, atual + delta)
    client.table("perfis").update({"xp_total": novo}).eq(
        ID_COLUNA_JOGADOR, id_usuario
    ).execute()
    return novo


def _rebaixar_cargo(client, id_usuario: int) -> str:
    """Rebaixa o cargo do culpado (Estagiário permanece; demais perdem um nível)."""
    resp = (
        client.table("perfis")
        .select("cargo")
        .eq(ID_COLUNA_JOGADOR, id_usuario)
        .execute()
    )
    if not resp.data:
        return "Estagiário"
    cargo = (resp.data[0].get("cargo") or "Estagiário").strip()
    rebaixos = {
        "Sócio": "Sênior",
        "Sênior": "Pleno",
        "Pleno": "Júnior",
        "Júnior": "Estagiário",
        "Estagiário": "Estagiário (rebaixado)",
    }
    novo = rebaixos.get(cargo, "Estagiário")
    client.table("perfis").update({"cargo": novo}).eq(
        ID_COLUNA_JOGADOR, id_usuario
    ).execute()
    return novo


def incidente_falsidade(
    processo_id: str,
    indice_carta: int,
    id_acusador: int = 6224,
) -> Dict[str, Any]:
    """
    Processa o Incidente de Falsidade.
    - processo_id: uuid do processo no Supabase
    - indice_carta: 0, 1 ou 2 (índice da carta contestada)
    - id_acusador: id do jogador que está arguindo

    Retorna dict com: resultado, mensagem, acusador_xp, acusador_moedas, culpado_rebaixado, etc.
    """
    if indice_carta not in (0, 1, 2):
        raise ValueError("indice_carta deve ser 0, 1 ou 2.")

    client = get_supabase_client()

    resp = client.table("processos").select("*").eq("id", processo_id).execute()
    if not resp.data:
        raise RuntimeError(f"Processo {processo_id} não encontrado.")
    processo = resp.data[0]

    if processo.get("incidente_arguido"):
        raise RuntimeError("Incidente de Falsidade já foi arguido neste caso.")

    cartas = processo.get("cartas_de_prova") or []
    if indice_carta >= len(cartas):
        raise ValueError("Índice de carta inválido.")

    carta = cartas[indice_carta]
    is_armadilha = bool(carta.get("armadilha"))

    resultado: Dict[str, Any] = {
        "processo_id": processo_id,
        "indice_carta": indice_carta,
        "descricao_carta": carta.get("descricao", ""),
        "incidente_arguido": True,
    }

    if is_armadilha:
        # Falsidade confirmada: acusador ganha XP; culpado é rebaixado
        novo_xp = _atualizar_xp(client, id_acusador, BONUS_XP_ACUSADOR)
        # Culpado: assumimos que foi o "Réu" (oponente); id_culpado pode vir do processo no futuro
        id_culpado = processo.get("id_culpado") or processo.get("id_réu")
        culpado_rebaixado = None
        if id_culpado is not None:
            culpado_rebaixado = _rebaixar_cargo(client, id_culpado)
        resultado.update({
            "resultado": "falsidade_confirmada",
            "mensagem": "Falsidade confirmada! Prova contestada era Carta Armadilha. Você ganhou +50 XP.",
            "acusador_xp_ganho": BONUS_XP_ACUSADOR,
            "acusador_xp_total": novo_xp,
            "culpado_rebaixado": culpado_rebaixado,
        })
    else:
        # Prova legítima: multe o acusador por má-fé (não deixa saldo negativo)
        resp_perfil = (
            client.table("perfis")
            .select("honorarios_moedas")
            .eq(ID_COLUNA_JOGADOR, id_acusador)
            .execute()
        )
        saldo_atual_val = float((resp_perfil.data or [{}])[0].get("honorarios_moedas", 0) or 0)
        valor_multar = min(MULTA_MA_FE, saldo_atual_val)
        saldo_atual = atualizar_saldo_moedas(client, id_acusador, -valor_multar)
        resultado.update({
            "resultado": "ma_fe_acusador",
            "mensagem": f"Prova legítima. Multa de {valor_multar:.0f} moedas por má-fé processual.",
            "acusador_multa": valor_multar,
            "acusador_moedas_depois": saldo_atual,
        })

    client.table("processos").update({
        "incidente_arguido": True,
        "incidente_resultado": resultado.get("resultado"),
        "incidente_indice_carta": indice_carta,
    }).eq("id", processo_id).execute()

    return resultado
