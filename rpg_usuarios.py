from typing import Any, Dict, List, Optional

from setup_usuario import get_mongo_collection


def _calcular_nivel(xp_total: int) -> int:
    """
    Calcula o nível com base no XP total.
    Regra (ajustável):
    - A cada 100 XP, o nível sobe 1.
    - Nível mínimo: 1.
    """
    if xp_total < 0:
        xp_total = 0
    return 1 + xp_total // 100


def _calcular_cargo(nivel: int) -> str:
    """
    Define o cargo com base no nível.
    """
    if nivel < 3:
        return "Estagiário"
    if nivel < 5:
        return "Júnior"
    if nivel < 7:
        return "Pleno"
    if nivel < 9:
        return "Sênior"
    return "Sócio"


def ganhar_xp(id_usuario: int, xp: int) -> Optional[Dict[str, Any]]:
    """
    Incrementa o xp_total de um usuário e recalcula nível/cargo.
    """
    if xp <= 0:
        print("O XP a ser ganho deve ser maior que zero.")
        return None

    collection = get_mongo_collection()
    doc = collection.find_one({"id": id_usuario})

    if not doc:
        print(f"Nenhum usuário encontrado com id {id_usuario}.")
        return None

    xp_atual = int(doc.get("xp_total", 0))
    novo_xp = xp_atual + xp
    nivel = _calcular_nivel(novo_xp)
    cargo = _calcular_cargo(nivel)

    collection.update_one(
        {"id": id_usuario},
        {
            "$set": {
                "xp_total": novo_xp,
                "nivel": nivel,
                "cargo": cargo,
            }
        },
    )

    print(
        f"Usuário {id_usuario} ganhou {xp} XP. "
        f"XP total: {novo_xp}. Nível: {nivel} ({cargo})."
    )

    return collection.find_one({"id": id_usuario})


def ajustar_honorarios(id_usuario: int, delta: int) -> Optional[Dict[str, Any]]:
    """
    Ajusta o campo honorarios (positivo para ganhar, negativo para gastar).
    Não permite que o valor fique negativo.
    """
    if delta == 0:
        print("O ajuste de honorários não pode ser zero.")
        return None

    collection = get_mongo_collection()
    doc = collection.find_one({"id": id_usuario})

    if not doc:
        print(f"Nenhum usuário encontrado com id {id_usuario}.")
        return None

    honorarios_atuais = int(doc.get("honorarios", 0))
    novo_valor = honorarios_atuais + delta

    if novo_valor < 0:
        print(
            f"Usuário {id_usuario} não possui honorários suficientes "
            f"para gastar {abs(delta)} (atual: {honorarios_atuais})."
        )
        return None

    collection.update_one(
        {"id": id_usuario},
        {
            "$set": {
                "honorarios": novo_valor,
            }
        },
    )

    sinal = "ganhou" if delta > 0 else "gastou"
    print(
        f"Usuário {id_usuario} {sinal} {abs(delta)} honorários. "
        f"Total atual: {novo_valor}."
    )

    return collection.find_one({"id": id_usuario})


def obter_perfil(id_usuario: int) -> Optional[Dict[str, Any]]:
    """
    Retorna (e imprime) o documento de um usuário.
    """
    from pprint import pprint

    collection = get_mongo_collection()
    doc = collection.find_one({"id": id_usuario})

    if not doc:
        print(f"Nenhum usuário encontrado com id {id_usuario}.")
        return None

    print("Perfil do usuário:")
    pprint(doc)
    return doc


def listar_perfis() -> List[Dict[str, Any]]:
    """
    Lista (e imprime) todos os perfis.
    """
    from pprint import pprint

    collection = get_mongo_collection()
    docs = list(collection.find({}))

    if not docs:
        print("Nenhum perfil encontrado.")
        return []

    print(f"Encontrados {len(docs)} perfis:")
    for doc in docs:
        pprint(doc)

    return docs

