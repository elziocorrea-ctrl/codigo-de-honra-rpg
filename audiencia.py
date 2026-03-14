"""
Mecânica de Audiência (REGRAS_MESTRE item 3):
- Atua como Testemunhas, Peritos, Escrivão.
- Responde baseado estritamente nas Cartas de Prova do caso.
- Introduz Eventos Aleatórios para testar a agilidade dos jogadores.
"""
import random
from typing import Any, Dict, List, Optional

try:
    from gerar_caso import get_supabase_client
except ImportError:
    get_supabase_client = None

PERSONAGENS = ["Testemunha", "Perito", "Escrivão"]
EVENTOS_ALEATORIOS = [
    "A testemunha está nervosa e começou a se contradizer.",
    "O perito solicita um momento para consultar suas anotações.",
    "O escrivão registra a pergunta e aguarda a resposta.",
    "Há um silêncio incômodo na sala antes da resposta.",
    "A testemunha hesita antes de responder.",
    "O perito levanta a mão pedindo esclarecimento à pergunta.",
]
CHANCE_EVENTO = 0.25


def _obter_processo(processo_id: str) -> Optional[Dict[str, Any]]:
    if not get_supabase_client:
        return None
    client = get_supabase_client()
    resp = client.table("processos").select("*").eq("id", processo_id).execute()
    return resp.data[0] if resp.data else None


def _gerar_resposta(personagem: str, cartas: List[Dict[str, Any]], pergunta: str) -> str:
    """Gera resposta baseada nas cartas de prova (regra-base, sem LLM)."""
    if not cartas:
        return f"Como {personagem}, não tenho acesso às provas deste caso no momento."
    carta = random.choice(cartas)
    desc = carta.get("descricao", "documento")
    tipo = carta.get("tipo", "prova")
    if personagem == "Testemunha":
        return (
            f"Como testemunha, posso confirmar que {desc} foi apresentada aos autos. "
            f"Quanto à sua pergunta — com base no que consta nos autos, "
            f"posso afirmar que esse documento é relevante para o caso."
        )
    if personagem == "Perito":
        return (
            f"Como perito, analisei {desc}. "
            f"Minha conclusão técnica está atrelada a essa prova. "
            f"A pergunta feita encontra respaldo — ou não — no conjunto probatório, em especial nesse item."
        )
    if personagem == "Escrivão":
        return (
            f"Como escrivão, registro que {desc} consta dos autos. "
            f"A pergunta foi anotada. Com base no que está documentado, "
            f"esse elemento integra o debate e deve ser considerado pelas partes."
        )
    return f"Com base nas provas dos autos, em especial {desc}, a resposta deve ser buscada no conjunto probatório."


def responder_audiencia(
    processo_id: str,
    pergunta: str,
    personagem: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Processa uma pergunta na audiência.
    Retorna: personagem, resposta, evento_aleatorio (opcional).
    """
    processo = _obter_processo(processo_id)
    if not processo:
        raise RuntimeError("Processo não encontrado.")

    cartas = processo.get("cartas_de_prova") or []
    p = personagem or random.choice(PERSONAGENS)
    resposta = _gerar_resposta(p, cartas, pergunta)

    evento: Optional[str] = None
    if random.random() < CHANCE_EVENTO:
        evento = random.choice(EVENTOS_ALEATORIOS)

    return {
        "processo_id": processo_id,
        "personagem": p,
        "pergunta": pergunta,
        "resposta": resposta,
        "evento_aleatorio": evento,
    }
