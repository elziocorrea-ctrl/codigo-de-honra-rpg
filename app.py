import os
import uuid
from typing import Any, Dict, List, Optional

# Carrega .env da raiz do projeto para SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY
try:
    from dotenv import load_dotenv
    _root = os.path.dirname(os.path.abspath(__file__))
    load_dotenv(os.path.join(_root, ".env"))
except ImportError:
    pass

from fastapi import FastAPI, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from rpg_usuarios import ajustar_honorarios, ganhar_xp, listar_perfis, obter_perfil

try:
    from gerar_caso import get_supabase_client
    from abrir_envelope import abrir_envelope as _abrir_envelope
    from incidente_falsidade import incidente_falsidade as _incidente_falsidade
    from audiencia import responder_audiencia as _responder_audiencia
    from visualizador_pje import render_pje_html
except ImportError:
    get_supabase_client = None
    _abrir_envelope = None
    _incidente_falsidade = None
    _responder_audiencia = None
    render_pje_html = None

try:
    from pje_engine import (
        intimar_reu_apos_peticao as _intimar_reu_apos_peticao,
        protocolar_sentenca_final as _protocolar_sentenca_final,
        registrar_movimentacao as _registrar_movimentacao,
        get_fases_por_rito as _get_fases_por_rito,
        sugerir_fundamento as _sugerir_fundamento,
        calcular_horas_restantes_preclusao_por_movimento as _calcular_horas_72h_mov,
        obter_ultimo_movimento_iso as _obter_ultimo_movimento_iso,
        processar_upload_lgpd as _processar_upload_lgpd,
        RITO_CIVEL,
        RITO_CRIMINAL,
        RITO_JEC,
        RITO_JECRIM,
    )
except ImportError:
    _intimar_reu_apos_peticao = None
    _protocolar_sentenca_final = None
    _registrar_movimentacao = None
    _get_fases_por_rito = None
    _sugerir_fundamento = None
    _calcular_horas_72h_mov = None
    _obter_ultimo_movimento_iso = None
    _processar_upload_lgpd = None
    RITO_CIVEL = "CIVEL"
    RITO_CRIMINAL = "CRIMINAL"
    RITO_JEC = "JEC"
    RITO_JECRIM = "JECRIM"


def _serialize(doc: Dict[str, Any]) -> Dict[str, Any]:
    doc = dict(doc)
    if "_id" in doc:
        doc["_id"] = str(doc["_id"])
    return doc


app = FastAPI(title="Código de Honra RPG")

# CORS para o frontend React (Lovable) consumir a API
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
        "http://localhost:8081",
        "http://127.0.0.1:8081",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/perfis")
def get_perfis() -> List[Dict[str, Any]]:
    docs = listar_perfis()
    return [_serialize(doc) for doc in docs]


@app.get("/perfis/{id_usuario}")
def get_perfil(id_usuario: int) -> Dict[str, Any]:
    doc = obter_perfil(id_usuario)
    if not doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    return _serialize(doc)


@app.get("/pje", response_class=HTMLResponse)
def pje_view(processo_id: Optional[str] = None) -> str:
    """
    Visualizador estilo PJe (TJMT) usando a timeline do Supabase.
    - Se processo_id não for informado, mostra o último processo do jogador 6224.
    Acesse em: http://localhost:8000/pje
    """
    if not render_pje_html:
        raise HTTPException(status_code=503, detail="Visualizador PJe não disponível.")
    try:
        return render_pje_html(id_jogador=6224, processo_id=processo_id)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/perfis/{id_usuario}/ganhar_xp")
def post_ganhar_xp(id_usuario: int, xp: int) -> Dict[str, Any]:
    doc = ganhar_xp(id_usuario, xp)
    if not doc:
        raise HTTPException(status_code=404, detail="Não foi possível aplicar XP")
    return _serialize(doc)


@app.post("/perfis/{id_usuario}/ajustar_honorarios")
def post_ajustar_honorarios(id_usuario: int, valor: int) -> Dict[str, Any]:
    doc = ajustar_honorarios(id_usuario, valor)
    if not doc:
        raise HTTPException(
            status_code=400,
            detail="Não foi possível ajustar honorários (usuário inexistente ou saldo insuficiente).",
        )
    return _serialize(doc)


# --- Supabase ---


@app.get("/supabase/diagnose")
def get_supabase_diagnose(criar_perfil: bool = False) -> Dict[str, Any]:
    """
    Diagnóstico da conexão Supabase. Abra http://localhost:8000/supabase/diagnose
    Para criar o perfil 6224 automaticamente: ?criar_perfil=true
    """
    result: Dict[str, Any] = {"supabase_configurado": bool(get_supabase_client)}
    if not get_supabase_client:
        result["erro"] = "Supabase não configurado (import falhou)"
        return result

    result["env"] = {
        "SUPABASE_URL": "ok" if os.environ.get("SUPABASE_URL") else "faltando",
        "SUPABASE_SERVICE_ROLE_KEY": "ok" if os.environ.get("SUPABASE_SERVICE_ROLE_KEY") else "faltando",
        "SUPABASE_KEY": "ok" if os.environ.get("SUPABASE_KEY") else "faltando",
    }

    try:
        client = get_supabase_client()
        result["cliente"] = "conectado"
    except Exception as e:
        result["cliente"] = "erro"
        result["erro_cliente"] = str(e)
        return result

    try:
        resp = client.table("perfis").select("id").limit(1).execute()
        result["tabela_perfis"] = "ok"
        result["perfis_count"] = len(resp.data or [])
    except Exception as e:
        result["tabela_perfis"] = "erro"
        result["erro_perfis"] = str(e)

    try:
        resp = client.table("processos").select("id").limit(1).execute()
        result["tabela_processos"] = "ok"
    except Exception as e:
        result["tabela_processos"] = "erro"
        result["erro_processos"] = str(e)

    if criar_perfil and result.get("tabela_perfis") == "ok":
        try:
            perfil = _criar_perfil_supabase_se_inexistente(client, 6224)
            result["perfil_criado"] = bool(perfil)
            if perfil:
                result["perfil"] = _serialize_supabase(perfil)
        except Exception as e:
            result["perfil_criado"] = False
            result["erro_criar_perfil"] = str(e)

    return result


def _serialize_supabase(doc: Dict[str, Any]) -> Dict[str, Any]:
    d = dict(doc)
    for k, v in list(d.items()):
        if hasattr(v, "hex") or str(type(v)).find("uuid") >= 0:
            d[k] = str(v)
        elif isinstance(v, list) and k == "cartas_de_prova":
            pass  # mantém JSON
    return d


# Usuário padrão: elziocorrea@gmail.com (Auth) → id_jogador 6224, saldo 8.300 moedas
ID_JOGADOR_PADRAO = 6224
SALDO_PADRAO_MOEDAS = 8300.0
# Custas processuais padrão para protocolo da petição inicial (debitadas do saldo do jogador)
CUSTAS_PROTOCOLAR = 200.0

def _criar_perfil_supabase_se_inexistente(client: Any, id_jogador: int) -> Optional[Dict[str, Any]]:
    """Cria o perfil padrão no Supabase se não existir. ID 6224 = usuário padrão com 8.300 moedas."""
    resp = client.table("perfis").select("*").eq("id_jogador", id_jogador).execute()
    if resp.data:
        return resp.data[0]
    saldo = SALDO_PADRAO_MOEDAS if id_jogador == ID_JOGADOR_PADRAO else 500
    dados = {
        "id": str(uuid.uuid4()),
        "id_jogador": id_jogador,
        "nome_completo": "Elzio",
        "cargo": "Estagiário",
        "honorarios_moedas": saldo,
        "xp_total": 0,
    }
    client.table("perfis").insert(dados).execute()
    resp = client.table("perfis").select("*").eq("id_jogador", id_jogador).execute()
    return resp.data[0] if resp.data else None


@app.post("/supabase/bootstrap/{id_jogador}")
def post_supabase_bootstrap(id_jogador: int = 6224) -> Dict[str, Any]:
    """Cria o perfil no Supabase se a tabela perfis existir. ID 6224 = 8.300 moedas (usuário padrão)."""
    if not get_supabase_client:
        raise HTTPException(status_code=503, detail="Supabase não configurado.")
    try:
        client = get_supabase_client()
        perfil = _criar_perfil_supabase_se_inexistente(client, id_jogador)
        if perfil:
            return _serialize_supabase(perfil)
        raise HTTPException(
            status_code=502,
            detail="Não foi possível criar o perfil. Execute supabase_migrations/000_perfis_processos.sql no Supabase.",
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/supabase/sync-perfil-padrao")
def post_sync_perfil_padrao() -> Dict[str, Any]:
    """
    Garante que o perfil do usuário padrão (ID 6224) exista.
    Se o perfil não existir, cria com 8.300 moedas (elziocorrea@gmail.com → id 6224).
    Se já existir, apenas atualiza nome; saldo é mantido (progresso do jogo).
    """
    if not get_supabase_client:
        raise HTTPException(status_code=503, detail="Supabase não configurado.")
    try:
        client = get_supabase_client()
        resp = client.table("perfis").select("*").eq("id_jogador", ID_JOGADOR_PADRAO).execute()
        if resp.data:
            client.table("perfis").update({"nome_completo": "Elzio"}).eq("id_jogador", ID_JOGADOR_PADRAO).execute()
            resp = client.table("perfis").select("*").eq("id_jogador", ID_JOGADOR_PADRAO).execute()
            return {"ok": True, "perfil": _serialize_supabase(resp.data[0]), "id_jogador": ID_JOGADOR_PADRAO}
        perfil = _criar_perfil_supabase_se_inexistente(client, ID_JOGADOR_PADRAO)
        return {"ok": True, "perfil": _serialize_supabase(perfil), "id_jogador": ID_JOGADOR_PADRAO}
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/supabase/perfil/{id_jogador}")
def get_supabase_perfil(id_jogador: int = 6224) -> Dict[str, Any]:
    if not get_supabase_client:
        raise HTTPException(status_code=503, detail="Supabase não configurado.")
    try:
        client = get_supabase_client()
        resp = client.table("perfis").select("*").eq("id_jogador", id_jogador).execute()
        if not resp.data:
            # Auto-bootstrap: tenta criar perfil padrão
            perfil = _criar_perfil_supabase_se_inexistente(client, id_jogador)
            if perfil:
                return _serialize_supabase(perfil)
            raise HTTPException(
                status_code=404,
                detail="Perfil não encontrado. Crie a tabela perfis no Supabase (000_perfis_processos.sql) e recarregue.",
            )
        return _serialize_supabase(resp.data[0])
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/supabase/processos")
def get_supabase_processos(id_jogador: int = 6224, limite: int = 20) -> List[Dict[str, Any]]:
    if not get_supabase_client:
        raise HTTPException(status_code=503, detail="Supabase não configurado.")
    try:
        client = get_supabase_client()
        resp = (
            client.table("processos")
            .select("*")
            .eq("id_jogador", id_jogador)
            .limit(limite)
            .execute()
        )
        data = resp.data or []
        return [_serialize_supabase(d) for d in data]
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/supabase/processos/{processo_id}")
def get_supabase_processo(processo_id: str) -> Dict[str, Any]:
    """Retorna um processo pelo ID (para detalhe e timeline)."""
    if not get_supabase_client:
        raise HTTPException(status_code=503, detail="Supabase não configurado.")
    try:
        client = get_supabase_client()
        resp = client.table("processos").select("*").eq("id", processo_id).limit(1).execute()
        if not resp.data:
            raise HTTPException(status_code=404, detail="Processo não encontrado.")
        return _serialize_supabase(resp.data[0])
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/supabase/processos/{processo_id}/andamentos")
def get_supabase_andamentos(processo_id: str) -> List[Dict[str, Any]]:
    """Timeline do processo (movimentações). Usado pelo sistema completo e pelo frontend React."""
    if not get_supabase_client:
        raise HTTPException(status_code=503, detail="Supabase não configurado.")
    try:
        client = get_supabase_client()
        resp = (
            client.table("andamentos")
            .select("*")
            .eq("processo_id", processo_id)
            .order("data_hora")
            .execute()
        )
        data = resp.data or []
        return [_serialize_supabase(d) for d in data]
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/supabase/abrir-envelope")
def post_supabase_abrir_envelope(id_jogador: int = 6224, valor_causa: float = 1000.0) -> Dict[str, Any]:
    if not _abrir_envelope:
        raise HTTPException(status_code=503, detail="Supabase não configurado.")
    try:
        processo = _abrir_envelope(id_jogador=id_jogador, valor_causa=valor_causa, venceu=True)
        return _serialize_supabase(processo)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/supabase/incidente-falsidade")
def post_incidente_falsidade(
    processo_id: str,
    indice_carta: int,
    id_acusador: int = 6224,
) -> Dict[str, Any]:
    """Arguir falsidade em uma prova. Se for Carta Armadilha: +50 XP. Se legítima: multa 100 moedas."""
    if not _incidente_falsidade:
        raise HTTPException(status_code=503, detail="Incidente de Falsidade não disponível.")
    try:
        resultado = _incidente_falsidade(
            processo_id=processo_id,
            indice_carta=indice_carta,
            id_acusador=id_acusador,
        )
        return _serialize_supabase(resultado)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/supabase/create-auth-user")
def create_auth_user(
    payload: Dict[str, Any] = Body(..., embed=False),
) -> Dict[str, Any]:
    """
    Cria um usuário no Supabase Auth (projeto do backend).
    Use para cadastrar um usuário que poderá fazer login no frontend.
    Body: { "email": "user@email.com", "password": "senha123" }
    Em produção, proteja ou remova este endpoint.
    """
    if not get_supabase_client:
        raise HTTPException(status_code=503, detail="Supabase não configurado.")
    email = (payload.get("email") or "").strip()
    password = payload.get("password") or ""
    if not email or not password:
        raise HTTPException(status_code=400, detail="email e password são obrigatórios.")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Senha deve ter pelo menos 6 caracteres.")
    try:
        client = get_supabase_client()
        result = client.auth.admin.create_user({
            "email": email,
            "password": password,
            "email_confirm": True,
        })
        user = getattr(result, "user", result)
        user_id = getattr(user, "id", None) or (user.get("id") if isinstance(user, dict) else None)
        return {
            "ok": True,
            "message": "Usuário criado. Use a tela de login com este e-mail e senha.",
            "user_id": str(user_id) if user_id else None,
        }
    except Exception as e:
        err = str(e).lower()
        if "already" in err or "registered" in err or "exists" in err:
            raise HTTPException(status_code=400, detail="Este e-mail já está cadastrado. Use a tela de login.")
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/supabase/audiencia")
def post_audiencia(processo_id: str, pergunta: str) -> Dict[str, Any]:
    """Envia pergunta para a audiência (Testemunha, Perito ou Escrivão) baseada nas cartas do caso."""
    if not _responder_audiencia:
        raise HTTPException(status_code=503, detail="Audiência não disponível.")
    try:
        resultado = _responder_audiencia(processo_id=processo_id, pergunta=pergunta)
        return _serialize_supabase(resultado)
    except RuntimeError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


# --- PJe Engine: protocolo de retorno (status, XP, 72h, processo, perfil) ---

def _pje_resposta(processo_id: str, id_jogador: int, status_processo: str, xp_ganho: Optional[int] = None, **extra: Any) -> Dict[str, Any]:
    """
    Protocolo de retorno: estado global do processo em cada clique.
    Inclui: status_processo, dono_da_vez, horas_restantes_72h, processo, perfil (honorarios_moedas).
    """
    out: Dict[str, Any] = {"status_processo": status_processo, **extra}
    if xp_ganho is not None:
        out["xp_ganho"] = xp_ganho
    if not get_supabase_client:
        return out
    try:
        client = get_supabase_client()
        resp_p = client.table("processos").select("*").eq("id", processo_id).limit(1).execute()
        if resp_p.data:
            proc = resp_p.data[0]
            out["processo"] = _serialize_supabase(proc)
            out["dono_da_vez"] = proc.get("dono_da_vez")
        if _obter_ultimo_movimento_iso and _calcular_horas_72h_mov:
            ultimo = _obter_ultimo_movimento_iso(processo_id, client)
            horas = _calcular_horas_72h_mov(ultimo)
            if horas is not None:
                out["horas_restantes_72h"] = round(horas, 2)
        resp_perfil = client.table("perfis").select("*").eq("id_jogador", id_jogador).limit(1).execute()
        if resp_perfil.data:
            out["perfil"] = _serialize_supabase(resp_perfil.data[0])
            out["honorarios_moedas"] = float(resp_perfil.data[0].get("honorarios_moedas", 0) or 0)
    except Exception:
        pass
    return out


@app.get("/pje/ritos")
def get_pje_ritos() -> Dict[str, Any]:
    """Retorna ritos disponíveis (CPC, CPP, Lei 9.099/95) para o seletor do frontend."""
    return {
        "ritos": [
            {"id": RITO_CIVEL, "label": "Cível", "lei": "Lei 13.105/15 (CPC)"},
            {"id": RITO_CRIMINAL, "label": "Criminal", "lei": "DL 3.689/41 (CPP)"},
            {"id": RITO_JEC, "label": "Juizados Especial Cível", "lei": "Lei 9.099/95"},
            {"id": RITO_JECRIM, "label": "Juizados Especial Criminal", "lei": "Lei 9.099/95"},
        ],
    }


@app.get("/pje/fases")
def get_pje_fases(rito: str = RITO_CIVEL) -> Dict[str, Any]:
    """Retorna as fases processuais do rito (artigos CPC/CPP/Lei 9.099/95)."""
    if not _get_fases_por_rito:
        raise HTTPException(status_code=503, detail="Motor de ritos não disponível.")
    rito = (rito or RITO_CIVEL).strip().upper()
    fases = _get_fases_por_rito(rito)
    return {"rito": rito, "fases": fases}


@app.get("/pje/fundamento")
def get_pje_fundamento(rito: str = RITO_CIVEL, fase: str = "") -> Dict[str, Any]:
    """Sugere fundamento legal para a fase (artigos CPC/CPP)."""
    if not _sugerir_fundamento:
        raise HTTPException(status_code=503, detail="Motor de ritos não disponível.")
    texto = _sugerir_fundamento(rito or RITO_CIVEL, fase)
    return {"rito": rito, "fase": fase, "texto_fundamento": texto}


@app.get("/pje/processos/{processo_id}/prazo")
def get_pje_prazo(processo_id: str) -> Dict[str, Any]:
    """Retorna horas restantes para preclusão (72h) a partir do último movimento."""
    if not get_supabase_client or not _obter_ultimo_movimento_iso or not _calcular_horas_72h_mov:
        raise HTTPException(status_code=503, detail="Motor PJe não configurado.")
    try:
        client = get_supabase_client()
        ultimo = _obter_ultimo_movimento_iso(processo_id, client)
        horas = _calcular_horas_72h_mov(ultimo)
        return {"processo_id": processo_id, "horas_restantes_72h": round(horas, 2) if horas is not None else None}
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/pje/ajuizar")
def post_pje_ajuizar(
    processo_id: str,
    id_jogador: int = 6224,
    inicio_iso: Optional[str] = None,
    fim_iso: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Protocola a petição inicial (Ajuizar) e intima o réu.
    Retorna: status_processo, xp_ganho, horas_restantes_72h, processo, perfil (honorarios_moedas).
    """
    if not _intimar_reu_apos_peticao:
        raise HTTPException(status_code=503, detail="Motor PJe não configurado.")
    try:
        # Executa a lógica principal (intimação e transição de fase)
        resultado = _intimar_reu_apos_peticao(
            processo_id=processo_id,
            id_autor=id_jogador,
            inicio_iso=inicio_iso,
            fim_iso=fim_iso,
        )
        # Custas processuais: debita valor fixo do saldo do jogador (sem deixar negativo)
        if get_supabase_client and CUSTAS_PROTOCOLAR > 0:
            try:
                client = get_supabase_client()
                resp = (
                    client.table("perfis")
                    .select("honorarios_moedas")
                    .eq("id_jogador", id_jogador)
                    .limit(1)
                    .execute()
                )
                if resp.data:
                    atual = float(resp.data[0].get("honorarios_moedas", 0) or 0)
                    debito = min(CUSTAS_PROTOCOLAR, atual)
                    novo = round(atual - debito, 2)
                    client.table("perfis").update({"honorarios_moedas": novo}).eq(
                        "id_jogador", id_jogador
                    ).execute()
                    resultado["custas_cobradas"] = debito
                    resultado["saldo_apos_custas"] = novo
            except Exception:
                # Falha em registrar custas não deve quebrar o fluxo principal
                pass
        status = resultado.get("novo_status", "CONTESTACAO")
        xp = None
        if resultado.get("xp_peticao_fundamentada"):
            xp = resultado["xp_peticao_fundamentada"].get("xp_ganho")
        return _pje_resposta(
            processo_id,
            id_jogador,
            status,
            xp_ganho=xp,
            bonus_celeridade=resultado.get("bonus_celeridade"),
            custas_cobradas=resultado.get("custas_cobradas"),
        )
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/pje/anexar-prova")
def post_pje_anexar_prova(processo_id: str, id_jogador: int = 6224, descricao: Optional[str] = None) -> Dict[str, Any]:
    """
    Registra juntada/análise de prova (movimentação). Retorna status e cronômetro 72h atualizado.
    """
    if not get_supabase_client or not _registrar_movimentacao:
        raise HTTPException(status_code=503, detail="Motor PJe não configurado.")
    try:
        client = get_supabase_client()
        resp = client.table("processos").select("status").eq("id", processo_id).limit(1).execute()
        if not resp.data:
            raise HTTPException(status_code=404, detail="Processo não encontrado.")
        status_atual = (resp.data[0].get("status") or "aberto") or "aberto"
        evento = (descricao or "Prova juntada aos autos (análise de convencimento).").strip()
        _registrar_movimentacao(
            processo_id=processo_id,
            evento=evento,
            responsavel=f"Advogado (ID {id_jogador})",
            status_atual=status_atual,
        )
        return _pje_resposta(processo_id, id_jogador, status_atual)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/pje/sentenciar")
def post_pje_sentenciar(
    processo_id: str,
    id_vencedor: int = 6224,
    rito: str = RITO_CIVEL,
    responsavel: str = "Magistrado",
) -> Dict[str, Any]:
    """
    Profere sentença e encerra o ciclo (protocolar_sentenca_final).
    Retorna: status_processo (TRANSITADO_JULGADO), honorarios, processo, perfil, horas_restantes_72h.
    """
    if not _protocolar_sentenca_final:
        raise HTTPException(status_code=503, detail="Motor PJe não configurado.")
    try:
        rito = (rito or RITO_CIVEL).strip().upper()
        resultado = _protocolar_sentenca_final(
            processo_id=processo_id,
            id_vencedor=id_vencedor,
            rito=rito,
            responsavel=responsavel,
        )
        return _pje_resposta(
            processo_id,
            id_vencedor,
            "TRANSITADO_JULGADO",
            honorarios=resultado.get("honorarios"),
            processo_concluido=resultado.get("processo_concluido", True),
        )
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/pje/lgpd-teste")
def post_pje_lgpd_teste(conteudo: str, processo_id: str = "teste-lgpd", id_jogador: int = ID_JOGADOR_PADRAO) -> Dict[str, Any]:
    """
    Endpoint de teste do Protocolo LGPD.
    - Recebe um texto cru (ex.: com nomes/endereços reais)
    - Processa via pje_engine.processar_upload_lgpd
    - Retorna o texto anonimizado (Cuiabá/Bairro Pedra 90 etc.) e o tamanho.
    Útil para validar que:
    - Dados reais são anonimizados
    - gc.collect() é chamado no fluxo (ver console/log do backend)
    """
    if not _processar_upload_lgpd:
        raise HTTPException(status_code=503, detail="Protocolo LGPD não disponível.")
    try:
        anon_bytes, tamanho = _processar_upload_lgpd(conteudo.encode("utf-8"), "teste.txt", processo_id, id_jogador)
        return {
            "ok": True,
            "tamanho": tamanho,
            "conteudo_anonimizado": anon_bytes.decode("utf-8", errors="replace"),
        }
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    from fastapi.responses import Response
    return Response(status_code=204)  # No Content - evita 404 no console


@app.get("/", response_class=HTMLResponse)
def painel() -> str:
    """
    Interface simples em HTML para visualizar e interagir com o perfil.
    """
    return """
<!DOCTYPE html>
<html lang="pt-BR">
  <head>
    <meta charset="UTF-8" />
    <title>Código de Honra RPG</title>
    <style>
      body {
        font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        background: #0f172a;
        color: #e5e7eb;
        margin: 0;
        padding: 2rem;
        display: flex;
        justify-content: center;
      }
      .card {
        background: #111827;
        border-radius: 1rem;
        padding: 2rem;
        max-width: 640px;
        width: 100%;
        box-shadow: 0 20px 40px rgba(0, 0, 0, 0.5);
        border: 1px solid #1f2937;
      }
      h1 {
        margin-top: 0;
        font-size: 1.8rem;
        color: #facc15;
      }
      .row {
        display: flex;
        gap: 1rem;
        margin-bottom: 1rem;
        flex-wrap: wrap;
      }
      .field {
        flex: 1;
        min-width: 120px;
      }
      .label {
        font-size: 0.75rem;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: #9ca3af;
      }
      .value {
        font-size: 1.1rem;
        margin-top: 0.25rem;
      }
      button {
        border-radius: 999px;
        border: none;
        padding: 0.5rem 1rem;
        background: #2563eb;
        color: white;
        cursor: pointer;
        font-weight: 500;
        font-size: 0.9rem;
        display: inline-flex;
        align-items: center;
        gap: 0.25rem;
      }
      button:hover {
        background: #1d4ed8;
      }
      button.secondary {
        background: #374151;
      }
      button.secondary:hover {
        background: #4b5563;
      }
      input {
        background: #020617;
        border-radius: 999px;
        border: 1px solid #1f2937;
        padding: 0.4rem 0.8rem;
        color: #e5e7eb;
        width: 100px;
      }
      .actions {
        display: flex;
        gap: 0.75rem;
        flex-wrap: wrap;
      }
      .status {
        margin-top: 1rem;
        font-size: 0.85rem;
        color: #9ca3af;
        min-height: 1.2rem;
      }
      .status.error {
        color: #f97373;
      }
      .badge {
        display: inline-flex;
        align-items: center;
        padding: 0.25rem 0.6rem;
        border-radius: 999px;
        background: #1e293b;
        font-size: 0.75rem;
        color: #93c5fd;
      }
      .editor-card {
        margin-top: 1.5rem;
        padding-top: 1.5rem;
        border-top: 1px solid #1f2937;
      }
      textarea {
        width: 100%;
        min-height: 160px;
        border-radius: 0.75rem;
        border: 1px solid #1f2937;
        background: #020617;
        color: #e5e7eb;
        padding: 0.75rem;
        resize: vertical;
        font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Monaco,
          Consolas, "Liberation Mono", "Courier New", monospace;
      }
      .hint {
        margin-top: 0.4rem;
        font-size: 0.75rem;
        color: #6b7280;
      }
      .supabase-card {
        margin-top: 1.5rem;
        padding-top: 1.5rem;
        border-top: 1px solid #1f2937;
      }
      .supabase-card h2 {
        font-size: 1.1rem;
        color: #a78bfa;
        margin-bottom: 1rem;
      }
      .processo-item {
        background: #0f172a;
        border-radius: 0.5rem;
        padding: 0.75rem;
        margin-bottom: 0.5rem;
        border: 1px solid #1f2937;
        font-size: 0.85rem;
      }
      .processo-item .caso { font-weight: 600; color: #e5e7eb; }
      .processo-item .valor { color: #9ca3af; }
      .processo-item .armadilha { color: #fbbf24; font-size: 0.75rem; }
      .carta-item {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 0.5rem;
        padding: 0.5rem;
        background: #0f172a;
        border-radius: 0.25rem;
        margin-top: 0.25rem;
        font-size: 0.8rem;
      }
      .carta-item .desc { flex: 1; color: #9ca3af; }
      .carta-item button { flex-shrink: 0; font-size: 0.75rem; padding: 0.25rem 0.5rem; }
      .incidente-ja-arguido { font-size: 0.75rem; color: #6b7280; margin-top: 0.25rem; }
      .audiencia-card { margin-top: 1.5rem; padding-top: 1.5rem; border-top: 1px solid #1f2937; }
      .audiencia-card h2 { font-size: 1.1rem; color: #34d399; margin-bottom: 0.75rem; }
      .audiencia-chat { background: #0f172a; border-radius: 0.5rem; padding: 1rem; min-height: 120px; max-height: 300px; overflow-y: auto; margin-bottom: 0.5rem; font-size: 0.9rem; }
      .audiencia-msg { margin-bottom: 0.5rem; }
      .audiencia-msg .who { font-weight: 600; color: #34d399; }
      .audiencia-msg .evento { font-style: italic; color: #fbbf24; margin-top: 0.25rem; }
      .audiencia-msg .text { color: #9ca3af; }
      .audiencia-input { display: flex; gap: 0.5rem; flex-wrap: wrap; }
      .audiencia-input select { flex: 1; min-width: 150px; background: #020617; border: 1px solid #1f2937; color: #e5e7eb; padding: 0.4rem; border-radius: 0.5rem; }
      .audiencia-input input { flex: 2; min-width: 200px; background: #020617; border: 1px solid #1f2937; color: #e5e7eb; padding: 0.4rem 0.75rem; border-radius: 0.5rem; }
      .fraude-badge { background: #7f1d1d; color: #fca5a5; padding: 0.5rem; border-radius: 0.5rem; font-weight: 600; margin-bottom: 0.5rem; }
      .editor-disabled { opacity: 0.5; pointer-events: none; }
    </style>
  </head>
  <body>
    <div class="card">
      <h1>Código de Honra RPG</h1>
      <div class="row">
        <div class="field">
          <div class="label">ID</div>
          <div class="value" id="id-valor">6224</div>
        </div>
        <div class="field">
          <div class="label">Nome</div>
          <div class="value" id="nome"></div>
        </div>
        <div class="field">
          <div class="label">Cargo</div>
          <div class="value"><span class="badge" id="cargo"></span></div>
        </div>
      </div>

      <div class="row">
        <div class="field">
          <div class="label">Nível</div>
          <div class="value" id="nivel"></div>
        </div>
        <div class="field">
          <div class="label">XP Total</div>
          <div class="value" id="xp_total"></div>
        </div>
        <div class="field">
          <div class="label">Honorários</div>
          <div class="value" id="honorarios"></div>
        </div>
      </div>

      <div class="row">
        <div class="field">
          <div class="label">Ganhar XP</div>
          <div class="actions">
            <button onclick="ganharXp(10)">+10 XP</button>
            <button onclick="ganharXp(50)">+50 XP</button>
            <button onclick="ganharXp(100)">+100 XP</button>
          </div>
        </div>
      </div>

      <div class="row">
        <div class="field">
          <div class="label">Ajustar honorários</div>
          <div class="actions">
            <button class="secondary" onclick="ajustarHonorarios(-50)">-50</button>
            <button class="secondary" onclick="ajustarHonorarios(-10)">-10</button>
            <button onclick="ajustarHonorarios(50)">+50</button>
            <button onclick="ajustarHonorarios(100)">+100</button>
          </div>
        </div>
      </div>

      <div class="status" id="status"></div>

      <div class="supabase-card">
        <h2>Supabase (Moedas e Casos)</h2>
        <div class="row">
          <div class="field">
            <div class="label">Moedas</div>
            <div class="value" id="supabase-moedas">-</div>
          </div>
          <div class="field">
            <div class="label">XP</div>
            <div class="value" id="supabase-xp">-</div>
          </div>
          <div class="field">
            <div class="label">Nome</div>
            <div class="value" id="supabase-nome">-</div>
          </div>
        </div>
        <div class="row">
          <div class="field" style="width: 100%; min-width: 0;">
            <div class="label">Casos abertos</div>
            <div id="supabase-processos"></div>
            <div class="actions" style="margin-top: 0.5rem;">
              <button onclick="abrirEnvelope()">Abrir envelope</button>
            </div>
          </div>
        </div>
      </div>

      <div class="audiencia-card">
        <h2>Audiência (Chat)</h2>
        <p class="hint">Pergunte aos personagens (Testemunha, Perito, Escrivão). Respostas baseadas nas Cartas de Prova do caso.</p>
        <div class="audiencia-chat" id="audiencia-chat"></div>
        <div class="audiencia-input">
          <select id="audiencia-processo">
            <option value="">Selecione um caso</option>
          </select>
          <input type="text" id="audiencia-pergunta" placeholder="Digite sua pergunta..." />
          <button onclick="enviarPerguntaAudiencia()">Enviar</button>
        </div>
      </div>

      <div class="editor-card">
        <div class="row">
          <div class="field" style="width: 100%; min-width: 0;">
            <div class="label">Editor de Petições (Anti-IA)</div>
            <div id="editor-fraude-badge" class="fraude-badge" style="display:none;">⚠️ Suspeito de Fraude</div>
            <textarea
              id="peticao-editor"
              placeholder="Digite manualmente sua petição aqui. Colar e copiar estão desativados para garantir autenticidade."
            ></textarea>
            <div class="hint" id="peticao-editor-hint">
              Aguardando sua vez para peticionar. onPaste e onCopy bloqueados. Velocidade de digitação monitorada para evitar uso de textos gerados por IA.
            </div>
          </div>
        </div>
      </div>
    </div>

    <script>
      const ID_USUARIO = 6224;

      function setStatus(msg, isError = false) {
        const el = document.getElementById("status");
        el.textContent = msg;
        el.className = "status" + (isError ? " error" : "");
      }

      async function carregarPerfil() {
        try {
          setStatus("Carregando perfil...");
          const resp = await fetch(`/perfis/${ID_USUARIO}`);
          if (!resp.ok) {
            throw new Error("Erro ao carregar perfil");
          }
          const data = await resp.json();
          document.getElementById("nome").textContent = data.nome ?? "-";
          document.getElementById("cargo").textContent = data.cargo ?? "-";
          document.getElementById("nivel").textContent = data.nivel ?? "-";
          document.getElementById("xp_total").textContent =
            data.xp_total ?? 0;
          document.getElementById("honorarios").textContent =
            data.honorarios ?? 0;
          setStatus("Perfil atualizado.");
        } catch (err) {
          console.error(err);
          setStatus("Não foi possível carregar o perfil.", true);
        }
      }

      async function ganharXp(qtd) {
        try {
          setStatus(`Aplicando +${qtd} XP...`);
          const params = new URLSearchParams({ xp: String(qtd) });
          const resp = await fetch(
            `/perfis/${ID_USUARIO}/ganhar_xp?` + params.toString(),
            { method: "POST" }
          );
          if (!resp.ok) {
            throw new Error("Erro ao ganhar XP");
          }
          await carregarPerfil();
        } catch (err) {
          console.error(err);
          setStatus("Erro ao aplicar XP.", true);
        }
      }

      async function ajustarHonorarios(valor) {
        try {
          const sinal = valor > 0 ? "+" : "";
          setStatus(`Ajustando honorários em ${sinal}${valor}...`);
          const params = new URLSearchParams({ valor: String(valor) });
          const resp = await fetch(
            `/perfis/${ID_USUARIO}/ajustar_honorarios?` + params.toString(),
            { method: "POST" }
          );
          if (!resp.ok) {
            const data = await resp.json().catch(() => ({}));
            const msg =
              data.detail ||
              "Não foi possível ajustar honorários (talvez saldo insuficiente).";
            throw new Error(msg);
          }
          await carregarPerfil();
        } catch (err) {
          console.error(err);
          setStatus(err.message || "Erro ao ajustar honorários.", true);
        }
      }

      carregarPerfil();
      carregarSupabase();

      async function carregarSupabase() {
        try {
          const [perfilResp, processosResp] = await Promise.all([
            fetch("/supabase/perfil/" + ID_USUARIO).catch(() => null),
            fetch("/supabase/processos?id_jogador=" + ID_USUARIO).catch(() => null)
          ]);
          let p = null;
          if (perfilResp && perfilResp.ok) {
            p = await perfilResp.json();
          } else if (perfilResp && perfilResp.status === 404) {
            const bootstrapResp = await fetch("/supabase/bootstrap/" + ID_USUARIO, { method: "POST" }).catch(() => null);
            if (bootstrapResp && bootstrapResp.ok) p = await bootstrapResp.json();
            else {
              const errJson = bootstrapResp ? await bootstrapResp.json().catch(() => ({})) : {};
              const detail = errJson.detail || "Supabase com erro.";
              setStatus(detail + " [Diagnóstico: /supabase/diagnose]", true);
            }
          }
          if (p) {
            document.getElementById("supabase-moedas").textContent = p.honorarios_moedas ?? "-";
            document.getElementById("supabase-xp").textContent = p.xp_total ?? "-";
            document.getElementById("supabase-nome").textContent = p.nome_completo ?? "-";
          }
          if (processosResp && processosResp.ok) {
            const list = await processosResp.json();
            window.processosList = list || [];
            const el = document.getElementById("supabase-processos");
            const sel = document.getElementById("audiencia-processo");
            if (sel) {
              sel.innerHTML = "<option value=\\\"\\\">Selecione um caso</option>" +
                (list || []).map(c => `<option value="${c.id || ""}">${c.caso_descricao || c.tema || "Caso"}</option>`).join("");
            }
            if (!list || list.length === 0) {
              el.innerHTML = "<span class=\\\"hint\\\">Nenhum caso aberto ainda.</span>";
            } else {
              el.innerHTML = list.map(c => {
                const cartas = c.cartas_de_prova || [];
                const jaArguido = !!c.incidente_arguido;
                const processoId = String(c.id || "");
                const casoNome = c.caso_descricao || c.tema || "Caso";
                const valor = c.valor_causa ?? c.sucumbencia_total ?? 0;
                const cartasHtml = cartas.map((k, i) => {
                  const desc = (k.descricao || "Prova") + (k.armadilha ? " ⚠️" : "");
                  const btn = !jaArguido ? "<button onclick=\\\"arguirFalsidade('" + processoId.replace(/'/g, "\\\\'") + "', " + i + ")\\\">Arguir falsidade</button>" : "";
                  return "<div class=\\\"carta-item\\\"><span class=\\\"desc\\\">" + (i + 1) + ". " + desc + "</span>" + btn + "</div>";
                }).join("");
                return "<div class=\\\"processo-item\\\"><span class=\\\"caso\\\">" + casoNome + "</span><span class=\\\"valor\\\"> | Valor: " + valor + " moedas</span>" +
                  (c.tem_carta_armadilha ? "<span class=\\\"armadilha\\\"> | Contém Carta Armadilha</span>" : "") +
                  (jaArguido ? "<div class=\\\"incidente-ja-arguido\\\">Incidente já arguido neste caso.</div>" : "") +
                  cartasHtml + "</div>";
              }).join("");
            }

            // Dono da vez e desbloqueio do Editor Anti-IA
            const editor = document.getElementById("peticao-editor");
            const editorHint = document.getElementById("peticao-editor-hint");
            let processoDaVez = null;
            if (list && list.length) {
              processoDaVez = list.find(c => {
                const dono = c.dono_da_vez;
                const st = (c.status || "").toString().toUpperCase();
                return String(dono) === String(ID_USUARIO) && (st.includes("AGUARDANDO") || st.includes("PETICAO_INICIAL"));
              }) || null;
            }
            window.processoDaVez = processoDaVez;
            const isMyTurn = !!processoDaVez;
            if (editor) {
              editor.readOnly = !isMyTurn;
              editor.classList.toggle("editor-disabled", !isMyTurn);
            }
            if (editorHint) {
              editorHint.textContent = isMyTurn
                ? "Sua vez: digite a Petição Inicial para o processo em Cuiabá. onPaste e onCopy bloqueados; Anti-IA ativo."
                : "Aguardando sua vez para peticionar. onPaste e onCopy bloqueados. Velocidade de digitação monitorada.";
            }
            if (isMyTurn && !sessionStorage.getItem("peticao_timer_start")) {
              sessionStorage.setItem("peticao_timer_start", Date.now().toString());
            }
          }
        } catch (err) {
          console.warn("Supabase não disponível:", err);
        }
      }

      async function abrirEnvelope() {
        try {
          setStatus("Abrindo envelope...");
          const params = new URLSearchParams({ id_jogador: String(ID_USUARIO), valor_causa: "1000" });
          const resp = await fetch("/supabase/abrir-envelope?" + params, { method: "POST" });
          if (!resp.ok) {
            const d = await resp.json().catch(() => ({}));
            throw new Error(d.detail || "Erro ao abrir envelope.");
          }
          await carregarSupabase();
          setStatus("Envelope aberto! Caso salvo no Supabase.");
        } catch (err) {
          console.error(err);
          setStatus(err.message || "Erro ao abrir envelope.", true);
        }
      }

      async function enviarPerguntaAudiencia() {
        const sel = document.getElementById("audiencia-processo");
        const inp = document.getElementById("audiencia-pergunta");
        const chat = document.getElementById("audiencia-chat");
        if (!sel || !inp || !chat) return;
        const processoId = sel.value;
        const pergunta = inp.value?.trim();
        if (!processoId || !pergunta) {
          setStatus("Selecione um caso e digite uma pergunta.", true);
          return;
        }
        try {
          setStatus("Enviando pergunta à audiência...");
          const params = new URLSearchParams({ processo_id: processoId, pergunta });
          const resp = await fetch("/supabase/audiencia?" + params, { method: "POST" });
          const data = await resp.json().catch(() => ({}));
          if (!resp.ok) throw new Error(data.detail || "Erro na audiência.");
          const html = `<div class="audiencia-msg"><span class="who">Você:</span> <span class="text">${escapeHtml(pergunta)}</span></div>` +
            `<div class="audiencia-msg"><span class="who">${escapeHtml(data.personagem || "?")}:</span> <span class="text">${escapeHtml(data.resposta || "")}</span>` +
            (data.evento_aleatorio ? `<div class="evento">${escapeHtml(data.evento_aleatorio)}</div>` : "") + "</div>";
          chat.innerHTML += html;
          chat.scrollTop = chat.scrollHeight;
          inp.value = "";
          setStatus("Resposta recebida.");
        } catch (err) {
          console.error(err);
          setStatus(err.message || "Erro ao enviar pergunta.", true);
        }
      }
      function escapeHtml(t) { const d = document.createElement("div"); d.textContent = t; return d.innerHTML; }

      async function arguirFalsidade(processoId, indiceCarta) {
        try {
          setStatus("Processando Incidente de Falsidade...");
          const params = new URLSearchParams({
            processo_id: processoId,
            indice_carta: String(indiceCarta),
            id_acusador: String(ID_USUARIO)
          });
          const resp = await fetch("/supabase/incidente-falsidade?" + params, { method: "POST" });
          const data = await resp.json().catch(() => ({}));
          if (!resp.ok) throw new Error(data.detail || "Erro ao arguir falsidade.");
          setStatus(data.mensagem || "Incidente processado.");
          await carregarSupabase();
        } catch (err) {
          console.error(err);
          setStatus(err.message || "Erro ao arguir falsidade.", true);
        }
      }

      // Segurança Anti-IA: bloqueio de copy/paste e monitor de velocidade de digitação
      const editor = document.getElementById("peticao-editor");
      const fraudeBadge = document.getElementById("editor-fraude-badge");
      if (editor) {
        if (sessionStorage.getItem("peticao_suspeito_fraude") === "true") {
          if (fraudeBadge) fraudeBadge.style.display = "block";
          editor.dataset.suspeitoFraude = "true";
        }
        // Bloqueia colar
        editor.addEventListener("paste", (event) => {
          event.preventDefault();
          setStatus(
            "Colar está desativado no editor de petições para garantir autenticidade do texto.",
            true
          );
        });

        // Bloqueia copiar
        editor.addEventListener("copy", (event) => {
          event.preventDefault();
          setStatus(
            "Copiar está desativado no editor de petições para evitar reaproveitamento automático.",
            true
          );
        });

        // Monitor simples de velocidade de digitação
        let janelaInicio = Date.now();
        let charsDigitados = 0;

        editor.addEventListener("keydown", (event) => {
          // Considera apenas teclas de caractere (ignora Ctrl, Shift etc.)
          if (
            event.key.length === 1 &&
            !event.ctrlKey &&
            !event.metaKey &&
            !event.altKey
          ) {
            charsDigitados += 1;
          }
        });

        editor.addEventListener("input", () => {
          const agora = Date.now();
          const segundos = (agora - janelaInicio) / 1000;

          // Avalia a cada 10 segundos de digitação
          if (segundos >= 10) {
            const cps = charsDigitados / segundos; // caracteres por segundo

            // Limite bem conservador: acima de ~8 cps de forma contínua levanta alerta
            if (cps > 8) {
              document.getElementById("editor-fraude-badge").style.display = "block";
              editor.dataset.suspeitoFraude = "true";
              try { sessionStorage.setItem("peticao_suspeito_fraude", "true"); } catch (_) {}
              setStatus(
                "Velocidade de digitação muito alta detectada. Petição marcada como Suspeito de Fraude.",
                true
              );
            } else {
              setStatus("Digitação dentro de um padrão humano saudável.");
            }

            // Reinicia a janela
            janelaInicio = agora;
            charsDigitados = 0;
          }
        });
      }
    </script>
  </body>
</html>
    """

