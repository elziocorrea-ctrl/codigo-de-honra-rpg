"""
Gameplay — fluxo de jogo baseado no REGRAS_MESTRE.md.
Roda dentro do Docker e executa: identificação, sorteio de caso, 3 cartas,
20% Carta Armadilha, sucumbência 70/15/15 e persistência no Supabase.
"""
from typing import Any, Dict

from financeiro import atualizar_honorarios, calcular_sucumbencia
from gerar_caso import (
    gerar_deck_cartas,
    get_supabase_client,
    identificar_usuario,
    sortear_tema,
)


ID_JOGADOR = 6224
VALOR_CAUSA_MOEDAS = 1000.0


def aplicar_sucumbencia_ao_vencer(
    client: Any, id_jogador: int, valor_causa: float
) -> Dict[str, float]:
    """
    Cálculo de vitória (REGRAS_MESTRE item 4):
    70% ao advogado (vencedor), 15% Juiz, 15% Promotor.
    Com valor_causa 1.000: +700 moedas ao saldo do jogador.
    """
    sucumbencia = calcular_sucumbencia(valor_causa)
    novo_saldo = atualizar_honorarios(id_jogador, sucumbencia["advogado"], client)
    return {**sucumbencia, "novo_saldo_advogado": novo_saldo}


def rodar_gameplay(venceu: bool = True) -> Dict[str, Any]:
    """
    Executa uma rodada completa de gameplay:
    1. Identificação (perfil Elzio, ID 6224, cargo Estagiário)
    2. Sorteio de caso (ex: Cobrança Indevida em Cuiabá, 1.000 moedas)
    3. Distribuição de 3 cartas (WhatsApp, E-mail, Pix, Contrato, Depoimento)
    4. Lógica de risco: 20% de uma ser Carta Armadilha (falsa=True)
    5. Se venceu: aplica sucumbência 70/15/15
    6. Persistência na tabela processos
    """
    print("=" * 55)
    print("CÓDIGO DE HONRA — GAMEPLAY (REGRAS_MESTRE)")
    print("=" * 55)

    # 1. Identificação
    print("\n[1] IDENTIFICAÇÃO")
    client = get_supabase_client()
    perfil = identificar_usuario(client, id_usuario=ID_JOGADOR)
    nome = perfil.get("nome_completo") or ""
    cargo = perfil.get("cargo") or ""
    saldo_antes = float(perfil.get("honorarios_moedas", 0) or 0)

    if "Elzio" not in str(nome):
        print(f"   Aviso: nome atual é '{nome}' (esperado: Elzio).")
    else:
        print(f"   Nome: {nome} ✓")
    if cargo != "Estagiário":
        print(f"   Aviso: cargo atual é '{cargo}' (esperado: Estagiário).")
    else:
        print(f"   Cargo: {cargo} ✓")
    print(f"   ID: {ID_JOGADOR} | Saldo: {saldo_antes} moedas")

    # 2. Sorteio de caso
    print("\n[2] SORTEIO DE CASO")
    tema = sortear_tema()
    caso_descricao = f"{tema} em Cuiabá"
    print(f"   Processo: {caso_descricao}")
    print(f"   Valor da causa: {VALOR_CAUSA_MOEDAS:.0f} moedas")

    # 3 e 4. Distribuição de provas + lógica de risco (20% Armadilha)
    print("\n[3] DISTRIBUIÇÃO DE PROVAS (3 cartas)")
    deck, tem_armadilha = gerar_deck_cartas()
    for i, carta in enumerate(deck, 1):
        falsa = carta.get("armadilha", False)
        etq = " [Carta Armadilha — falsa=True]" if falsa else ""
        print(f"   Carta {i}: {carta.get('descricao', '-')}{etq}")
    print(f"   Lógica de risco: 20% → Carta Armadilha presente: {tem_armadilha}")

    # 5. Cálculo de vitória (sucumbência 70/15/15)
    print("\n[4] CÁLCULO DE VITÓRIA (Sucumbência 70/15/15)")
    sucumbencia = calcular_sucumbencia(VALOR_CAUSA_MOEDAS)
    saldo_depois = saldo_antes
    if venceu:
        saldo_depois = atualizar_honorarios(
            ID_JOGADOR, sucumbencia["advogado"], client
        )
        print(f"   Advogado (você): +{sucumbencia['advogado']:.0f} moedas (70%)")
        print(f"   Juiz: {sucumbencia['juiz']:.0f} moedas (15%)")
        print(f"   Promotor: {sucumbencia['promotor']:.0f} moedas (15%)")
        print(f"   Saldo: {saldo_antes:.0f} → {saldo_depois:.0f} moedas")
    else:
        print("   Derrota: sem distribuição de honorários.")

    # 6. Persistência
    print("\n[5] PERSISTÊNCIA (tabela processos)")
    processo = {
        "id_jogador": ID_JOGADOR,
        "caso_descricao": caso_descricao,
        "valor_causa": VALOR_CAUSA_MOEDAS,
        "cartas_de_prova": deck,
        "tem_carta_armadilha": tem_armadilha,
        "sucumbencia_total": sucumbencia["total"],
        "sucumbencia_advogado": sucumbencia["advogado"],
        "sucumbencia_juiz": sucumbencia["juiz"],
        "sucumbencia_promotor": sucumbencia["promotor"],
        "saldo_moedas_antes": saldo_antes,
        "saldo_moedas_depois": saldo_depois,
        "venceu": venceu,
        "status": "aberto",
    }
    client.table("processos").insert(processo).execute()
    print("   Estado do processo salvo na tabela 'processos' do Supabase.")

    print("\n" + "=" * 55)
    return processo


if __name__ == "__main__":
    rodar_gameplay(venceu=True)
