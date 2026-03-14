import json
import os
import random
from typing import Any, Dict, List, Tuple

from dotenv import load_dotenv
from supabase import Client, create_client


def get_supabase_client() -> Client:
    """
    Inicializa o client do Supabase usando o arquivo odigo-de-honra-rpg.env.
    """
    env_path = os.path.join(
        os.path.dirname(__file__),
        "REGRAS_MESTRE.md",
        "odigo-de-honra-rpg.env",
    )
    load_dotenv(env_path)

    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_KEY")

    if not url or not key:
        raise RuntimeError(
            "SUPABASE_URL ou SUPABASE_KEY não encontrados no arquivo odigo-de-honra-rpg.env."
        )

    return create_client(url, key)


TEMAS_JURIDICOS = [
    "Danos Morais",
    "Cobrança",
    "Rescisão Contratual",
    "Responsabilidade Civil",
    "Direito do Consumidor",
    "Ação de Despejo",
    "Execução de Título Extrajudicial",
]

# Cartas de prova em contexto de escritório digital
PROVAS_POSIVEIS = [
    "Print de WhatsApp: prova comum, mas fácil de ser contestada por falta de ata notarial.",
    "E-mail corporativo: prova documental forte com rastro digital.",
    "Contrato assinado digitalmente: prova de alta fidelidade.",
    "Comprovante de transferência (PIX): prova financeira direta.",
    "Depoimento escrito: relato de uma testemunha.",
]


def sortear_tema() -> str:
    return random.choice(TEMAS_JURIDICOS)


def gerar_deck_cartas() -> Tuple[List[Dict[str, Any]], bool]:
    """
    Gera 3 cartas de prova.
    Com 20% de chance, uma delas será transformada em Carta Armadilha.
    """
    deck: List[Dict[str, Any]] = []

    for _ in range(3):
        deck.append(
            {
                "tipo": "prova",
                "armadilha": False,
                "descricao": random.choice(PROVAS_POSIVEIS),
            }
        )

    tem_armadilha = False
    if random.random() < 0.20:
        indice_armadilha = random.randrange(3)
        deck[indice_armadilha] = {
            "tipo": "carta_armadilha",
            "armadilha": True,
            "descricao": "Documento adulterado (ex: PDF editado): parece autêntico, mas com falha oculta. Gatilho para Incidente de Falsidade.",
        }
        tem_armadilha = True

    return deck, tem_armadilha


def calcular_sucumbencia_70_15_15(valor_base: float) -> Dict[str, float]:
    """
    Aplica a regra de sucumbência 70/15/15 em cima de um valor base.
    Retorna a divisão do prêmio em três partes.
    """
    jogador = round(valor_base * 0.70, 2)
    equipe = round(valor_base * 0.15, 2)
    sistema = round(valor_base * 0.15, 2)

    return {
        "total": round(valor_base, 2),
        "jogador": jogador,
        "equipe": equipe,
        "sistema": sistema,
    }


def gerar_caso_inicial(
    id_jogador: int = 6224,
    moedas_base: float = 500.0,
) -> Dict[str, Any]:
    """
    Gera um caso inicial completo e salva na tabela 'processos' do Supabase.
    """
    supabase = get_supabase_client()

    tema = sortear_tema()
    deck, tem_armadilha = gerar_deck_cartas()
    premio = calcular_sucumbencia_70_15_15(moedas_base)

    processo: Dict[str, Any] = {
        "id_jogador": id_jogador,
        "tema": tema,
        "cartas_de_prova": deck,  # campo JSON
        "tem_carta_armadilha": tem_armadilha,
        "premio_total": premio["total"],
        "premio_jogador": premio["jogador"],
        "premio_equipe": premio["equipe"],
        "premio_sistema": premio["sistema"],
        "status": "inicial",
    }

    print("Caso inicial gerado:")
    print(json.dumps(processo, indent=2, ensure_ascii=False))

    try:
        resultado = supabase.table("processos").insert(processo).execute()
    except Exception as exc:
        print("\nFalha ao salvar na tabela 'processos' do Supabase:")
        print(exc)
        raise

    print("\nCaso inicial salvo na tabela 'processos'.")
    print(resultado)

    return processo


if __name__ == "__main__":
    gerar_caso_inicial()

