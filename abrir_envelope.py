import json
from typing import Any, Dict

from financeiro import atualizar_honorarios, calcular_sucumbencia
from gerar_caso import (
    gerar_deck_cartas,
    get_supabase_client,
    identificar_usuario,
    sortear_tema,
)


VALOR_CAUSA_PADRAO = 2000.0
ID_JOGADOR_PADRAO = 6224
SALDO_MINIMO = 500


def sortear_caso() -> Dict[str, Any]:
    """Sorteia tema jurídico e define valor da causa."""
    tema = sortear_tema()
    return {
        "descricao": f"{tema} em Cuiabá",
        "valor_causa": VALOR_CAUSA_PADRAO,
    }


def abrir_envelope(
    id_jogador: int = ID_JOGADOR_PADRAO,
    valor_causa: float = VALOR_CAUSA_PADRAO,
    venceu: bool = True,
) -> Dict[str, Any]:
    """
    Abre um novo caso:
    - identifica o jogador no Supabase;
    - sorteia o caso e o deck de 3 cartas de prova (com 20% de chance de Carta Armadilha);
    - aplica a sucumbência 70/15/15 (700/150/150 quando valor_causa = 1000);
    - se venceu=True, atualiza o saldo de moedas do jogador (parte do Advogado);
    - persiste o caso na tabela 'processos'.
    """
    client = get_supabase_client()

    perfil = identificar_usuario(client, id_usuario=id_jogador)
    saldo_antes = float(perfil.get("honorarios_moedas", 0) or 0)

    if saldo_antes < SALDO_MINIMO:
        raise RuntimeError(
            f"Saldo insuficiente. Disponível: {saldo_antes} moedas. "
            f"Mínimo recomendado: {SALDO_MINIMO} moedas."
        )
    print(f"Saldo disponível: {saldo_antes} moedas ✓")

    caso = sortear_caso()
    # Garante que usamos o valor_causa passado, mas mantém a descrição padrão.
    caso["valor_causa"] = valor_causa

    deck, tem_armadilha = gerar_deck_cartas()
    sucumbencia = calcular_sucumbencia(valor_causa)

    saldo_depois = saldo_antes
    if venceu:
        saldo_depois = atualizar_honorarios(
            id_jogador, sucumbencia["advogado"], client
        )

    processo: Dict[str, Any] = {
        "id_jogador": id_jogador,
        "caso_descricao": caso["descricao"],
        "valor_causa": caso["valor_causa"],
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

    print("\n" + "=" * 50)
    print("RESUMO DO CASO")
    print("=" * 50)
    print(f"Tema: {processo['caso_descricao']}")
    print(f"Valor da causa: {processo['valor_causa']} moedas")
    print(f"Carta Armadilha presente: {'Sim' if tem_armadilha else 'Não'}")
    print("\nPROVAS RECEBIDAS:")
    for i, carta in enumerate(processo["cartas_de_prova"], 1):
        arm = " [ARMADILHA]" if carta.get("armadilha") else ""
        print(f"  {i}. {carta.get('descricao', '-')}{arm}")
    print("=" * 50)
    print("\n(JSON completo salvo em processos)")

    try:
        resultado = client.table("processos").insert(processo).execute()
    except Exception as exc:
        print("\nFalha ao salvar o caso na tabela 'processos' do Supabase:")
        print(exc)
        raise

    print("\nCaso salvo na tabela 'processos'.")
    print(resultado)

    if resultado.data and len(resultado.data) > 0:
        processo["id"] = resultado.data[0].get("id")
    return processo


if __name__ == "__main__":
    abrir_envelope()

