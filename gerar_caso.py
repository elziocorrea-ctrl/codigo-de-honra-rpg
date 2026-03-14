import json
import os
import random
from typing import Any, Dict, List, Tuple

from dotenv import load_dotenv
from supabase import Client, create_client


def get_supabase_client() -> Client:
    """
    Inicializa o client do Supabase usando o arquivo odigo-de-honra-rpg.env
    (ou variáveis de ambiente já injetadas no container).
    Prefere SUPABASE_SERVICE_ROLE_KEY (ignora RLS) se existir.
    """
    env_path = os.path.join(
        os.path.dirname(__file__),
        "REGRAS_MESTRE.md",
        "odigo-de-honra-rpg.env",
    )
    load_dotenv(env_path)

    url = os.environ.get("SUPABASE_URL")
    # service_role ignora RLS; use para scripts backend
    service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    anon_key = os.environ.get("SUPABASE_KEY")
    key = service_key or anon_key

    if service_key:
        print("Usando SUPABASE_SERVICE_ROLE_KEY (acesso total, ignora RLS).")
    else:
        print("Aviso: SUPABASE_SERVICE_ROLE_KEY não definida; usando SUPABASE_KEY (anon). Pode retornar 0 linhas se RLS estiver ativo.")

    if not url or not key:
        raise RuntimeError(
            "SUPABASE_URL e SUPABASE_KEY (ou SUPABASE_SERVICE_ROLE_KEY) não encontrados. "
            "Verifique o arquivo odigo-de-honra-rpg.env ou as variáveis do container."
        )

    return create_client(url, key)


ID_COLUNA_JOGADOR = "id_jogador"


def identificar_usuario(client: Client, id_usuario: int = 6224) -> Dict[str, Any]:
    """
    Busca o perfil do usuário no Supabase e verifica os dados básicos.
    Espera encontrar: nome 'Elzio' e cargo 'Estagiário'.
    Tabela assumida: 'perfis', com colunas: id (uuid), id_jogador (int),
    nome_completo (text), cargo (text), honorarios_moedas (numeric), xp_total (int).
    """
    resp = client.table("perfis").select("*").eq(ID_COLUNA_JOGADOR, id_usuario).execute()

    if not resp.data:
        # Fallback: buscar todos os perfis (precisa de service_role para ver linhas)
        todos = client.table("perfis").select("*").execute()
        total = len(todos.data) if todos.data else 0

        if total == 0:
            print(
                "Diagnóstico: a API retornou 0 linhas em 'perfis'. "
                "Use SUPABASE_SERVICE_ROLE_KEY no .env (Project Settings > API no Supabase)."
            )
            raise RuntimeError(
                f"Usuário com id {id_usuario} não encontrado na tabela 'perfis' do Supabase."
            )

        if total == 1:
            # Um único perfil: marcar como id_jogador 6224 e usar
            row = todos.data[0]
            pk = row.get("id")
            if pk is None:
                raise RuntimeError("Tabela 'perfis' não possui coluna 'id' (uuid).")
            client.table("perfis").update({ID_COLUNA_JOGADOR: id_usuario}).eq("id", pk).execute()
            row[ID_COLUNA_JOGADOR] = id_usuario
            print("Perfil único encontrado; id_jogador definido como", id_usuario)
            perfil = row
        else:
            print(
                f"Diagnóstico: existem {total} perfis e nenhum tem id_jogador={id_usuario}. "
                "No SQL Editor do Supabase, rode: update public.perfis set id_jogador = 6224 where id = '<uuid_do_seu_perfil>';"
            )
            raise RuntimeError(
                f"Usuário com id {id_usuario} não encontrado na tabela 'perfis' do Supabase."
            )
    else:
        perfil = resp.data[0]

    nome = perfil.get("nome_completo")
    cargo = perfil.get("cargo")

    print("Perfil carregado do Supabase:", perfil)

    if nome is not None and "Elzio" not in str(nome):
        print(f"Aviso: nome no Supabase é '{nome}', esperado conter 'Elzio'.")
    if cargo is not None and cargo != "Estagiário":
        print(f"Aviso: cargo no Supabase é '{cargo}', esperado 'Estagiário'.")

    return perfil


TEMAS_JURIDICOS = [
    "Danos Morais",
    "Cobrança",
    "Cobrança Indevida",
    "Rescisão Contratual",
    "Responsabilidade Civil",
    "Direito do Consumidor",
    "Ação de Despejo",
    "Execução de Título Extrajudicial",
]

# Cartas de prova em contexto de escritório digital (texto e provas documentais)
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
            "descricao": (
                "Documento adulterado (ex: PDF editado): parece autêntico, "
                "mas com falha oculta. Gatilho para Incidente de Falsidade."
            ),
        }
        tem_armadilha = True

    return deck, tem_armadilha


# Re-exporta do módulo financeiro (Motor Financeiro 70/15/15)
from financeiro import atualizar_honorarios, calcular_sucumbencia

def calcular_sucumbencia_70_15_15(valor_base: float) -> Dict[str, float]:
    """Alias para financeiro.calcular_sucumbencia (retrocompat)."""
    return calcular_sucumbencia(valor_base)


def atualizar_saldo_moedas(
    client: Client, id_usuario: int, ganho_advogado: float
) -> float:
    """Alias para financeiro.atualizar_honorarios (retrocompat)."""
    return atualizar_honorarios(id_usuario, ganho_advogado, client=client)


def gerar_caso(
    id_jogador: int = 6224,
    valor_base: float = 500.0,
) -> Dict[str, Any]:
    """
    Gera um caso, sorteia tema e cartas de prova,
    aplica a sucumbência 70/15/15 e atualiza o saldo de moedas
    do Advogado no Supabase.
    Também grava o caso na tabela 'processos'.
    """
    client = get_supabase_client()
    perfil = identificar_usuario(client, id_usuario=id_jogador)

    tema = sortear_tema()
    deck, tem_armadilha = gerar_deck_cartas()
    sucumbencia = calcular_sucumbencia_70_15_15(valor_base)

    saldo_antes = float(perfil.get("honorarios_moedas", 0) or 0)
    saldo_depois = atualizar_saldo_moedas(
        client, id_usuario=id_jogador, ganho_advogado=sucumbencia["advogado"]
    )

    processo: Dict[str, Any] = {
        "id_jogador": id_jogador,
        "tema": tema,
        "cartas_de_prova": deck,  # campo JSON
        "tem_carta_armadilha": tem_armadilha,
        "sucumbencia_total": sucumbencia["total"],
        "sucumbencia_advogado": sucumbencia["advogado"],
        "sucumbencia_juiz": sucumbencia["juiz"],
        "sucumbencia_promotor": sucumbencia["promotor"],
        "saldo_moedas_antes": saldo_antes,
        "saldo_moedas_depois": saldo_depois,
        "status": "inicial",
    }

    print("Caso gerado:")
    print(json.dumps(processo, indent=2, ensure_ascii=False))

    try:
        resultado = client.table("processos").insert(processo).execute()
    except Exception as exc:
        print("\nFalha ao salvar o caso na tabela 'processos' do Supabase:")
        print(exc)
        raise

    print("\nCaso salvo na tabela 'processos'.")
    print(resultado)

    return processo


if __name__ == "__main__":
    gerar_caso()

