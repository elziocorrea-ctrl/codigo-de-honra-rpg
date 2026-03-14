import os
import uuid

from dotenv import load_dotenv
from pymongo import MongoClient

# Carrega .env da raiz do projeto (Supabase)
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))


def get_mongo_collection():
    """
    Retorna a coleção 'perfis' do banco MongoDB.
    Usa a variável de ambiente MONGO_URL (ou localhost:27017 por padrão).
    """
    env_path = os.path.join(
        os.path.dirname(__file__),
        "REGRAS_MESTRE.md",
        "odigo-de-honra-rpg.env",
    )
    load_dotenv(env_path)

    mongo_url = os.getenv("MONGO_URL", "mongodb://localhost:27017")

    client = MongoClient(mongo_url)
    db = client["codigo_de_honra"]
    return db["perfis"]


def inserir_usuario_inicial() -> None:
    collection = get_mongo_collection()

    dados_usuario = {
        "id": 6224,
        "nome": "Elzio",
        "cargo": "Estagiário",
        "xp_total": 0,
        "honorarios": 500,
    }

    # upsert para não duplicar se rodar o script mais de uma vez
    result = collection.update_one(
        {"id": dados_usuario["id"]},
        {"$set": dados_usuario},
        upsert=True,
    )

    if result.upserted_id is not None:
        print("Usuário inicial criado na coleção 'perfis'.")
    else:
        print("Usuário inicial atualizado na coleção 'perfis'.")


def inserir_perfil_supabase() -> None:
    """
    Cria ou atualiza o perfil do jogador (id_jogador=6224) na tabela 'perfis' do Supabase.
    Necessário para os endpoints /supabase/perfil, /supabase/processos e /supabase/abrir-envelope.
    """
    try:
        from gerar_caso import get_supabase_client
    except ImportError as e:
        print("Aviso: Supabase não disponível (gerar_caso não importável). Pulando criação de perfil no Supabase.")
        print("  Detalhe:", e)
        return

    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SUPABASE_KEY")
    if not url or not key:
        print("Aviso: SUPABASE_URL ou chave não definidas. Pulando criação de perfil no Supabase.")
        return

    try:
        client = get_supabase_client()
        id_jogador = 6224
        resp = client.table("perfis").select("id, id_jogador").eq("id_jogador", id_jogador).execute()

        dados_base = {
            "id_jogador": id_jogador,
            "nome_completo": "Elzio",
            "cargo": "Estagiário",
            "honorarios_moedas": 500,
            "xp_total": 0,
        }

        if resp.data and len(resp.data) > 0:
            client.table("perfis").update(dados_base).eq("id_jogador", id_jogador).execute()
            print("Perfil id_jogador=6224 atualizado na tabela 'perfis' do Supabase.")
        else:
            client.table("perfis").insert({**dados_base, "id": str(uuid.uuid4())}).execute()
            print("Perfil id_jogador=6224 criado na tabela 'perfis' do Supabase.")
    except Exception as e:
        print("Erro ao criar perfil no Supabase:", e)
        print("  Verifique se a tabela 'perfis' existe. Execute no SQL Editor do Supabase:")
        print("  create table if not exists public.perfis (")
        print("    id uuid primary key default gen_random_uuid(),")
        print("    id_jogador integer unique,")
        print("    nome_completo text,")
        print("    cargo text,")
        print("    honorarios_moedas numeric default 500,")
        print("    xp_total integer default 0);")


if __name__ == "__main__":
    inserir_usuario_inicial()
    inserir_perfil_supabase()

