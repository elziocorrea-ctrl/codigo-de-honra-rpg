"""
interface_pje.py

Portal processual do Código de Honra RPG — Dashboard Visual Law.
Glassmorphism, Motor de Ritos, Prazos 72h, Protocolo LGPD e Auditoria (ID 6224).
"""

from __future__ import annotations

import gc
from datetime import datetime
from typing import Any, Dict, List, Optional
import hashlib
import random
import re
import io

import streamlit as st
from streamlit_autorefresh import st_autorefresh

from PyPDF2 import PdfReader

from jecrim_templates import (
    template_composicao_civil,
    template_suspensao_condicional,
    template_transacao_penal,
)

from gerar_caso import ID_COLUNA_JOGADOR, get_supabase_client
import pje_engine
from pje_engine import (
    _agora_cuiaba,
    adicionar_xp,
    atermar_relato_para_inicial_jec,
    aplicar_multa_decurso_prazo,
    aplicar_preclusao_automatica_se_expirou,
    avaliar_valor_jec,
    calcular_horas_restantes_preclusao,
    calcular_horas_restantes_preclusao_por_movimento,
    confirmar_selecao_fundamento,
    cumprimento_sentenca,
    emitir_certidao_transito,
    gerar_hash_selo_autenticidade,
    get_fases_por_rito,
    get_kpis_auditoria,
    get_template_certidao_transito,
    get_template_fundamentacao,
    get_template_recurso_inominado,
    get_template_sentenca_merito,
    intimar_reu_apos_peticao,
    julgar_recurso_turma,
    protocolar_contestacao,
    processar_termo_audiencia,
    processar_upload_lgpd,
    protocolar_recurso_inominado,
    protocolar_sentenca_final,
    sortear_carta_surpresa,
    sugerir_fundamento,
    sugerir_fundamento_por_acao,
    listar_ramos_assunto,
    listar_areas_assunto,
    listar_assuntos_especificos,
    COMPETENCIA_POR_RAMO,
    obter_ultimo_movimento_iso,
    marcar_fundamento_usado,
    tentar_emitir_certidao_automatica,
    TEMPLATES_FUNDAMENTACAO_LEGAL,
    verificar_prazo_recurso,
    verificar_preclusao_72h,
    PREPARO_RECURSAL,
    RITO_CIVEL,
    RITO_CRIMINAL,
    RITO_JEC,
    RITO_JECRIM,
    gerar_certidao_narrativa,
    pode_usar_beneficio_9099,
    homologar_composicao_civil_jecrim,
    aplicar_transacao_penal_jecrim,
)


ID_JOGADOR = 6224  # default; no modo online, é definido via login (session_state)


def get_id_jogador_atual() -> int:
    try:
        return int(st.session_state.get("id_jogador", ID_JOGADOR))
    except Exception:
        return int(ID_JOGADOR)


def _is_admin() -> bool:
    """Admin: ID 6224 (visão especial de cartas armadilha)."""
    try:
        return int(st.session_state.get("id_jogador", ID_JOGADOR)) == 6224
    except Exception:
        return ID_JOGADOR == 6224


def sugerir_rito_por_texto(conteudo: str) -> Optional[str]:
    """Sugere um rito (CIVEL/CRIMINAL) a partir de palavras-chave no texto carregado."""
    t = (conteudo or "").lower()
    if not t:
        return None
    crim_kw = ["pena", "art. 121", "crime", "homic", "roubo", "furto"]
    civ_kw = ["consumidor", "danos morais", "indenização", "indenizacao", "contrato", "relação de consumo"]
    if any(k in t for k in crim_kw):
        return "CRIMINAL"
    if any(k in t for k in civ_kw):
        return "CIVEL"
    return None


def anonimizar_texto(conteudo: str) -> tuple[str, bool]:
    """
    Aplica anonimização básica LGPD:
    - CPFs: 000.000.000-00 -> ..*-
    - Nomes de Autor/Réu em caixa alta -> nomes fictícios
    - Endereços -> endereço genérico em Cuiabá
    Retorna (texto_anonimizado, houve_alteracao).
    """
    if not conteudo:
        return "", False
    original = conteudo
    texto = conteudo

    # Pequeno dicionário "cuiabano"
    nomes_cuiabanos = [
        "Benedito Silva",
        "Xisto da Costa",
        "Maria de Souza",
        "João Campos",
        "Luzia do Porto",
        "Pedro Rodrigues",
    ]
    logradouros_cuiabanos = [
        "Av. do CPA, Bairro Jardim Cuiabá, Cuiabá/MT",
        "Rua das Flores, Centro Norte, Cuiabá/MT",
        "Rua Treze de Junho, Bairro Porto, Cuiabá/MT",
        "Av. Miguel Sutil, Bairro Jardim Itália, Cuiabá/MT",
        "Rua Principal, Bairro Pedra 90, Cuiabá/MT",
    ]

    # Mapeamentos consistentes por sessão (origem -> fictício)
    mapa_nomes = st.session_state.get("lgpd_mapa_nomes") or {}
    mapa_logs = st.session_state.get("lgpd_mapa_logs") or {}

    # CPFs
    texto = re.sub(r"\d{3}\.\d{3}\.\d{3}-\d{2}", "..*-", texto)

    def _sub_nome(m: re.Match) -> str:
        papel = m.group(1)
        nome_orig = (m.group(2) or "").strip().upper()
        if not nome_orig:
            return m.group(0)
        if nome_orig not in mapa_nomes:
            mapa_nomes[nome_orig] = random.choice(nomes_cuiabanos)
        nome_fake = mapa_nomes[nome_orig]
        return f"{papel}: {nome_fake}"

    # Padrões como "AUTOR: FULANO DE TAL", "RÉU: CICLANO"
    texto = re.sub(
        r"(?im)\b(autor(?:a)?|réu|reu)\s*:\s*([A-ZÁÂÃÉÊÍÓÔÕÚÇ ]{3,})",
        _sub_nome,
        texto,
    )

    def _sub_logradouro(m: re.Match) -> str:
        full = m.group(0)
        chave = full.strip()
        if chave not in mapa_logs:
            mapa_logs[chave] = random.choice(logradouros_cuiabanos)
        return mapa_logs[chave]

    # Endereços reais -> logradouros genéricos de Cuiabá
    texto = re.sub(
        r"(?im)(rua|avenida|av\.)[^,\n]+(cuiab[aá]\/mt|mt)",
        _sub_logradouro,
        texto,
    )

    # Atualiza mapeamentos no session_state
    st.session_state["lgpd_mapa_nomes"] = mapa_nomes
    st.session_state["lgpd_mapa_logs"] = mapa_logs

    houve = texto != original
    return texto, houve


def _get_query_sala_code() -> Optional[str]:
    try:
        qp = st.query_params
        raw = qp.get("sala")
        if isinstance(raw, list):
            raw = raw[0] if raw else None
        code = (raw or "").strip().upper()
        return code or None
    except Exception:
        return None


def get_jogadores_na_sala(client, sala_code: str) -> List[Dict[str, Any]]:
    """
    Presença simples: agrega participantes a partir de mensagens recentes + processos vinculados.
    Retorna lista de {id, nome}.
    """
    sala_code = (sala_code or "").strip().upper()
    if not sala_code:
        return []

    players: Dict[str, Dict[str, Any]] = {}

    # 1) Chat recente
    try:
        msgs = (
            client.table("chat_mensagens")
            .select("sender_id,sender_nome,created_at")
            .eq("sala_code", sala_code)
            .order("created_at", desc=True)
            .limit(200)
            .execute()
        ).data or []
    except Exception:
        msgs = []
    for m in msgs:
        sid = m.get("sender_id")
        if sid is None:
            continue
        key = str(sid)
        players[key] = {"id": int(sid), "nome": m.get("sender_nome") or f"ID {sid}"}

    # 2) Processos na sala (autor/réu)
    try:
        procs = (
            client.table("processos")
            .select("id_autor,id_reu")
            .eq("sala_code", sala_code)
            .limit(200)
            .execute()
        ).data or []
    except Exception:
        procs = []
    for p in procs:
        for sid in [p.get("id_autor"), p.get("id_reu")]:
            if sid is None or int(sid) < 1:
                continue
            key = str(sid)
            if key not in players:
                players[key] = {"id": int(sid), "nome": f"ID {sid}"}

    return sorted(players.values(), key=lambda x: x["id"])


def _hash_senha(senha: str) -> str:
    return hashlib.sha256((senha or "").encode("utf-8")).hexdigest()


def login_ou_registrar_usuario(
    client, id_login: int, nome: str, senha: str, cargo_inicial: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """
    Autentica ou registra um usuário na tabela 'usuarios'.
    - Se id_jogador existir, verifica a senha.
    - Se não existir, cria com xp=100, moedas=500, assinatura='Gratuito'.
    Também garante um registro básico em 'perfis' para compatibilidade.
    """
    if id_login <= 0:
        st.error("ID inválido.")
        return None
    senha_h = _hash_senha(senha)
    try:
        resp = (
            client.table("usuarios")
            .select("*")
            .eq("id_jogador", id_login)
            .limit(1)
            .execute()
        )
        dados = resp.data or []
        if dados:
            u = dados[0]
            if u.get("senha_hash") != senha_h:
                st.error("Senha incorreta para este ID.")
                return None
            return u
        # Não existe: criar novo usuário
        payload = {
            "id_jogador": int(id_login),
            "nome": nome.strip() or f"Jogador {id_login}",
            "senha_hash": senha_h,
            "xp": 100,
            "moedas": 500,
            "assinatura": "Gratuito",
        }
        novo = client.table("usuarios").insert(payload).execute().data[0]
        # Garante perfil compatível
        try:
            client.table("perfis").upsert(
                {
                    ID_COLUNA_JOGADOR: int(id_login),
                    "nome_completo": payload["nome"],
                    "cargo": cargo_inicial or "Estagiário",
                    "honorarios_moedas": payload["moedas"],
                    "xp_total": payload["xp"],
                }
            ).execute()
        except Exception:
            pass
        return novo
    except Exception as e:
        st.error(f"Erro de autenticação: {e}")
        return None


def criar_sala_lobby(client, id_jogador: int) -> Optional[str]:
    """Cria uma sala no lobby de audiências na tabela 'salas_lobby'."""
    try:
        codigo = hashlib.md5(f"{id_jogador}|{datetime.utcnow().isoformat()}".encode("utf-8")).hexdigest()[:6].upper()
        client.table("salas_lobby").insert(
            {"codigo_acesso": codigo, "created_by": int(id_jogador), "juiz_id": None, "advogado_id": None, "reu_id": None}
        ).execute()
        return codigo
    except Exception as e:
        st.error(f"Erro ao criar sala: {e}")
        return None


def entrar_na_sala_lobby(client, codigo: str, id_jogador: int) -> Optional[Dict[str, Any]]:
    """Entra em uma sala_lobby existente pelo código de acesso."""
    try:
        resp = (
            client.table("salas_lobby")
            .select("*")
            .eq("codigo_acesso", codigo.upper())
            .limit(1)
            .execute()
        )
        dados = resp.data or []
        if not dados:
            st.error("Sala não encontrada para este código.")
            return None
        sala = dados[0]
        return sala
    except Exception as e:
        st.error(f"Erro ao entrar na sala: {e}")
        return None


def render_tela_inicio(client) -> None:
    """Tela inicial: Boas-vindas + identificação inteligente (login ou cadastro)."""
    st.markdown(
        """
<div class="landing-hero">
  <div class="landing-card">
    <div class="landing-pill">⚖️ Bem-vindo ao Judiciário Virtual</div>
    <h1>Código de Honra RPG</h1>
    <p>Simulador jurídico para treinar petições, audiências e sentenças em um ambiente gamificado.</p>
    <p>Informe seu nome e ID. Se já tiver cadastro, pediremos sua senha; se for seu primeiro acesso, vamos criar seu perfil.</p>
  </div>
</div>
""",
        unsafe_allow_html=True,
    )

    etapa = st.session_state.get("landing_etapa", "identificacao")

    if etapa == "identificacao":
        st.subheader("Identificação")
        nome = st.text_input("Nome completo", key="landing_nome")
        id_escolhido = st.number_input(
            "Seu ID (OAB / Matrícula)",
            min_value=1,
            step=1,
            key="landing_id_ident",
        )
        if st.button("Continuar", key="landing_btn_continuar", use_container_width=True):
            if not nome.strip() or id_escolhido <= 0:
                st.warning("Preencha nome e ID para continuar.")
            else:
                st.session_state["landing_nome_cache"] = nome.strip()
                st.session_state["landing_id"] = int(id_escolhido)
                try:
                    resp = (
                        client.table("usuarios")
                        .select("id_jogador")
                        .eq("id_jogador", int(id_escolhido))
                        .limit(1)
                        .execute()
                    )
                    dados = resp.data or []
                    st.session_state["landing_etapa"] = "login_existente" if dados else "cadastro_novo"
                except Exception:
                    st.session_state["landing_etapa"] = "cadastro_novo"
                st.rerun()
        return

    if etapa == "login_existente":
        st.subheader("Login")
        id_existente = st.session_state.get("landing_id", 0)
        nome_cache = st.session_state.get("landing_nome_cache", "")
        st.markdown(f"Encontramos um cadastro para o ID **{id_existente}**. Digite sua senha para entrar.")
        if nome_cache:
            st.caption(f"Nome informado: **{nome_cache}** (usar apenas para referência visual).")
        senha_login = st.text_input("Senha", type="password", key="landing_senha_login")
        col_ok, col_voltar = st.columns(2)
        with col_ok:
            if st.button("Entrar no sistema", key="landing_btn_entrar", use_container_width=True):
                u = login_ou_registrar_usuario(client, int(id_existente), "", senha_login)
                if u:
                    st.session_state["id_jogador"] = int(id_existente)
                    st.toast(f"Conectado como ID {int(id_existente)}", icon="✅")
                    st.session_state.pop("landing_etapa", None)
                    st.rerun()
        with col_voltar:
            if st.button("Voltar", key="landing_btn_voltar_login", use_container_width=True):
                for k in ["landing_etapa", "landing_nome_cache", "landing_id"]:
                    st.session_state.pop(k, None)
                st.rerun()
        return

    if etapa == "cadastro_novo":
        st.subheader("Primeiro acesso")
        novo_id = st.session_state.get("landing_id", 0)
        nome_cache = st.session_state.get("landing_nome_cache", "")
        st.markdown(f"ID escolhido: **{novo_id}**")
        if nome_cache:
            st.markdown(f"Nome: **{nome_cache}**")
        tipo = st.radio(
            "Como deseja jogar?",
            ["Advogado", "Estudante"],
            key="landing_tipo_perfil",
            horizontal=True,
        )
        senha_nova = st.text_input("Crie uma senha", type="password", key="landing_senha_nova")
        col_ok, col_voltar = st.columns(2)
        with col_ok:
            if st.button("Criar meu cadastro e entrar", key="landing_btn_cadastrar", use_container_width=True):
                if not nome_cache or not senha_nova.strip():
                    st.warning("Preencha nome e senha para criar o cadastro.")
                else:
                    u = login_ou_registrar_usuario(
                        client,
                        int(novo_id),
                        nome_cache,
                        senha_nova,
                        cargo_inicial=tipo,
                    )
                    if u:
                        st.session_state["id_jogador"] = int(novo_id)
                        st.success("Cadastro criado com sucesso. Bem-vindo ao Código de Honra RPG!")
                        for k in ["landing_etapa", "landing_nome_cache", "landing_id"]:
                            st.session_state.pop(k, None)
                        st.rerun()
        with col_voltar:
            if st.button("Voltar", key="landing_btn_voltar_cad", use_container_width=True):
                for k in ["landing_etapa", "landing_nome_cache", "landing_id"]:
                    st.session_state.pop(k, None)
                st.rerun()


def inject_css_visual_law() -> None:
    """Estética Glassmorphism, sidebar institucional, cards e animações (Fade-in, Typing, Hover)."""
    st.markdown(
        """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
@import url('https://fonts.googleapis.com/css2?family=Cinzel:wght@400;500;600;700;800;900&family=Crimson+Pro:ital,wght@0,300;0,400;0,500;0,600;0,700;1,300;1,400&display=swap');

:root {
  --bg0: #07090c;            /* quase preto */
  --bg1: #0b0f15;
  --panel: rgba(255,255,255,0.06);
  --panelBorder: rgba(255,255,255,0.10);
  --text: rgba(255,255,255,0.92);
  --muted: rgba(255,255,255,0.72);
  --tjmtNavy: #0d2137;
  --tjmtEmerald: #0a3d2e;
  --ok: #00c853;
  --danger: #ff3b30;
  --gold: #ffd700;
}

/* Tipografia base (Crimson Pro + Cinzel para títulos) */
html, body, [class*="st-"], .stApp {
  font-family: 'Crimson Pro', "Segoe UI", system-ui, -apple-system, Arial, sans-serif !important;
  color: var(--text);
}
h1, h2, h3, h4, h5, h6 {
  font-family: 'Cinzel', serif !important;
}

/* Fundo cinza muito escuro (quase preto) */
.stApp {
  background: radial-gradient(1200px 600px at 20% 0%, rgba(10,61,46,0.20) 0%, rgba(7,9,12,0.0) 55%),
              radial-gradient(1000px 520px at 90% 20%, rgba(13,33,55,0.22) 0%, rgba(7,9,12,0.0) 55%),
              linear-gradient(180deg, var(--bg0) 0%, var(--bg1) 100%);
}

/* Glassmorphism: painéis principais */
[data-testid="stAppViewContainer"] [data-testid="stVerticalBlock"] > div {
  background: var(--panel);
  border-radius: 14px;
  padding: 1rem;
  border: 1px solid var(--panelBorder);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
}
/* Sidebar: Gradiente Azul Marinho / Verde Esmeralda */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, var(--tjmtNavy) 0%, var(--tjmtEmerald) 50%, var(--tjmtNavy) 100%);
    border-right: 1px solid rgba(255,255,255,0.12);
}
[data-testid="stSidebar"] .stMarkdown { color: #e8f4f2; }

/* Blocos da sidebar por assunto */
.sidebar-block {
  background: rgba(255,255,255,0.06);
  border: 1px solid rgba(255,255,255,0.12);
  border-radius: 12px;
  padding: 12px 10px;
  margin-bottom: 12px;
}
.sidebar-block h4 { margin: 0 0 8px 0; font-size: 0.95rem; color: #e8f4f2; }

/* Landing page (tela inicial com imagem jurídica de fundo) */
.landing-hero {
  min-height: calc(100vh - 80px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 2rem 1rem;
  background-image:
    linear-gradient(135deg, rgba(7,9,12,0.75), rgba(7,9,12,0.90)),
    url("https://images.pexels.com/photos/5668473/pexels-photo-5668473.jpeg");
  background-size: cover;
  background-position: center;
}
.landing-card {
  max-width: 880px;
  width: 100%;
  background: rgba(10,15,25,0.92);
  border-radius: 18px;
  border: 1px solid rgba(255,255,255,0.16);
  box-shadow: 0 26px 60px rgba(0,0,0,0.75);
  padding: 28px 26px;
}
.landing-card h1 {
  margin: 0 0 0.25rem 0;
  font-size: 1.8rem;
}
.landing-card p {
  margin: 0.1rem 0;
  color: rgba(230,235,245,0.86);
}
.landing-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(0,200,83,0.16);
  border: 1px solid rgba(0,200,83,0.45);
  font-size: 0.78rem;
  color: rgba(230,255,240,0.9);
  margin-bottom: 8px;
}

/* Tema Lovable adaptado */
:root {
  --background: #101318;
  --foreground: #e8e0d0;
  --card: #161a21;
  --card-foreground: #e8e0d0;
  --primary: #c9a227;
  --primary-foreground: #101318;
  --secondary: #1e2330;
  --secondary-foreground: #c4beb0;
  --muted: #1b1f28;
  --muted-foreground: #6b7080;
  --destructive: #cc3333;
  --border: #252a35;
  --surface-elevated: #1a1f28;
  --surface-sunken: #0b0d10;
  --gold: #c9a227;
  --gold-dim: #8a7030;
  --gold-bright: #e0c050;
  --justice: #4080cc;
  --blood: #993333;
}

/* Tema Lovable adaptado (versão efetiva em :root, usada pelo layout) */
:root {
  --background: #101318;
  --foreground: #e8e0d0;
  --card: #161a21;
  --card-foreground: #e8e0d0;
  --primary: #c9a227;
  --primary-foreground: #101318;
  --secondary: #1e2330;
  --secondary-foreground: #c4beb0;
  --muted: #1b1f28;
  --muted-foreground: #6b7080;
  --destructive: #cc3333;
  --border: #252a35;
  --surface-elevated: #1a1f28;
  --surface-sunken: #0b0d10;
  --gold: #c9a227;
  --gold-dim: #8a7030;
  --gold-bright: #e0c050;
  --justice: #4080cc;
  --blood: #993333;
}

* { border-color: var(--border); }

body {
  background: var(--background);
  color: var(--foreground);
  font-family: 'Crimson Pro', serif;
  -webkit-font-smoothing: antialiased;
}

/* Gold gradient text */
.text-gold-gradient {
  background: linear-gradient(135deg, var(--gold-bright), #8a6020, var(--gold));
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}

/* Gold glow on cards */
.glow-gold {
  box-shadow: 0 0 20px rgba(201, 162, 39, 0.15), 0 0 40px rgba(201, 162, 39, 0.05);
}

/* Generic card */
.card {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 0.375rem;
}

.surface-elevated { background: var(--surface-elevated); }
.surface-sunken { background: var(--surface-sunken); }

/* Buttons base class (for custom HTML buttons if needed) */
.btn-primary {
  background: var(--primary);
  color: var(--primary-foreground);
  font-family: 'Cinzel', serif;
  font-weight: 600;
  border: none;
  border-radius: 0.375rem;
  padding: 0.5rem 1rem;
  cursor: pointer;
}
.btn-primary:hover { opacity: 0.9; }

/* Badges */
.badge {
  display: inline-flex;
  align-items: center;
  padding: 0.15rem 0.5rem;
  border-radius: 9999px;
  font-family: 'Cinzel', serif;
  font-size: 0.625rem;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  font-weight: 600;
}

/* XP bar */
.xp-bar { height: 6px; background: var(--surface-sunken); border-radius: 9999px; overflow: hidden; }
.xp-bar-fill { height: 100%; background: linear-gradient(to right, var(--gold-dim), var(--primary)); border-radius: 9999px; }

/* Labels */
.label {
  font-family: 'Cinzel', serif;
  font-size: 0.625rem;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--muted-foreground);
}

/* Scrollbar */
::-webkit-scrollbar { width: 6px; }
::-webkit-scrollbar-track { background: var(--surface-sunken); }
::-webkit-scrollbar-thumb { background: var(--gold-dim); border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: var(--gold); }

/* Inputs */
input, textarea, select {
  background: var(--surface-sunken);
  border: 1px solid var(--border);
  border-radius: 0.375rem;
  color: var(--foreground);
  font-family: 'Crimson Pro', serif;
}
input:focus, textarea:focus, select:focus {
  outline: none;
  box-shadow: 0 0 0 1px var(--primary);
}

/* Animations */
@keyframes pulse-gold {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.6; }
}
@keyframes slide-in {
  from { transform: translateY(10px); opacity: 0; }
  to { transform: translateY(0); opacity: 1; }
}
.animate-pulse-gold { animation: pulse-gold 2s ease-in-out infinite; }
.animate-slide-in { animation: slide-in 0.3s ease-out; }

/* Sidebar: cartão de perfil + avatar */
.perfil-card {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 14px 12px;
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
}
.perfil-row { display: flex; gap: 12px; align-items: center; }
.avatar-frame {
  width: 46px; height: 46px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  background: radial-gradient(circle at 30% 30%, rgba(224,192,80,0.30), rgba(16,19,24,0.20));
  border: 1px solid rgba(201,162,39,0.65);
  box-shadow: 0 0 0 2px rgba(201,162,39,0.22), 0 10px 22px rgba(0,0,0,0.35);
  font-size: 20px;
}
.perfil-meta { line-height: 1.05; }
.perfil-meta .nome { font-weight: 700; color: rgba(255,255,255,0.94); }
.perfil-meta .cargo { color: rgba(255,255,255,0.78); font-weight: 700; }
.perfil-meta .id { color: rgba(255,255,255,0.70); font-family: ui-monospace, Consolas, "Cascadia Mono", monospace; }

/* Inputs e botões: cantos arredondados */
.stButton > button,
[data-testid="stTextInput"] input,
[data-testid="stTextArea"] textarea,
[data-testid="stSelectbox"] div[role="combobox"],
[data-testid="stMultiSelect"] div[role="combobox"],
[data-testid="stNumberInput"] input,
[data-testid="stDateInput"] input,
[data-testid="stFileUploader"] section,
[data-testid="stRadio"] label,
[data-testid="stCheckbox"] label {
  border-radius: 10px !important;
}

.stButton > button {
  border: 1px solid rgba(255,255,255,0.18) !important;
  background: rgba(255,255,255,0.08) !important;
}
.stButton > button:hover {
  border-color: rgba(0,200,83,0.45) !important;
  background: rgba(0,200,83,0.10) !important;
}
.stButton > button:disabled,
.stButton > button[disabled] {
  background: rgba(128,128,128,0.35) !important;
  border-color: rgba(128,128,128,0.5) !important;
  color: rgba(255,255,255,0.5) !important;
  cursor: not-allowed !important;
}

/* Tirar nome do campo duplicado — deixar só o label visível (evitar sobreposição) */
[data-testid="stExpander"] summary,
[data-testid="stExpander"] [data-testid="stExpanderDetails"] {
  display: block !important;
  padding: 0.5rem 0 !important;
}
[data-testid="stExpander"] summary {
  line-height: 1.4 !important;
  padding-right: 2rem !important;
}
[data-testid="stVerticalBlock"] > div[data-testid="stVerticalBlock"] {
  margin-top: 0.25rem !important;
}
/* Esconder "nome do campo" duplicado em inputs — mostrar só o label */
[data-testid="stTextInput"] label p,
[data-testid="stTextArea"] label p,
[data-testid="stSelectbox"] label p,
[data-testid="stNumberInput"] label p {
  display: block !important;
}
[data-testid="stTextInput"] label,
[data-testid="stTextArea"] label,
[data-testid="stSelectbox"] label,
[data-testid="stNumberInput"] label {
  display: block !important;
  margin-bottom: 0.25rem !important;
}
[data-testid="stTextInput"] input,
[data-testid="stTextArea"] textarea {
  position: relative !important;
  z-index: 0 !important;
}
/* Esconder só a palavra "arrow_down" no selectbox (ícone do dropdown), sem esconder o valor selecionado */
[data-testid="stSelectbox"] [role="combobox"] > div > div:last-child,
[data-testid="stSelectbox"] [role="combobox"] > div > div:last-child span {
  font-size: 0 !important; line-height: 0 !important; width: 0 !important; min-width: 0 !important; overflow: hidden !important; text-indent: -9999px !important; opacity: 0 !important;
}
[data-testid="stSelectbox"] svg title { display: none !important; }

/* Esconder só o texto dos ícones (arrow) dentro de svg title — não mexe no resto */
svg title { display: none !important; }

/* Labels e textos secundários */
.stCaption, .stMarkdown p, .stMarkdown li { color: var(--muted); }
/* Saldo em dourado neon para ID 6224 */
.saldo-neon {
  color: var(--gold);
  text-shadow: 0 0 10px rgba(255,215,0,0.45), 0 0 24px rgba(255,215,0,0.18);
  font-weight: 800;
}
/* Cards: Verde Cível, Vermelho Criminal */
.card-civel { background: linear-gradient(135deg, rgba(0,80,60,0.38), rgba(0,120,80,0.18)); border: 1px solid rgba(0,200,83,0.30); border-left: 4px solid var(--ok); border-radius: 14px; padding: 14px; margin: 10px 0; }
.card-criminal { background: linear-gradient(135deg, rgba(90,10,35,0.40), rgba(140,10,55,0.18)); border: 1px solid rgba(255,59,48,0.28); border-left: 4px solid var(--danger); border-radius: 14px; padding: 14px; margin: 10px 0; }
.proc-card-title { color: var(--text); font-weight: 700; }
.proc-card-meta { color: var(--muted); font-size: 0.92rem; }

/* Card especial do MP (borda dourada) */
.card-mp-dourado {
  background: linear-gradient(135deg, rgba(70,40,10,0.75), rgba(20,10,0,0.85));
  border-radius: 16px;
  padding: 14px;
  margin: 10px 0;
  border: 1px solid rgba(255,215,0,0.85);
  box-shadow:
    0 0 0 1px rgba(0,0,0,0.65),
    0 14px 35px rgba(0,0,0,0.6),
    0 0 32px rgba(255,215,0,0.35);
}

/* Badges do stepper */
.stepper { display:flex; flex-wrap:wrap; gap:10px; margin: 6px 0 2px 0; }
.badge {
  display:inline-flex; align-items:center; gap:8px;
  padding: 6px 10px; border-radius: 999px;
  border: 1px solid rgba(255,255,255,0.16);
  background: rgba(255,255,255,0.07);
  font-weight: 800; font-size: 0.90rem;
}
.badge .dot { width: 8px; height: 8px; border-radius: 50%; background: rgba(255,255,255,0.45); }
.badge.current { box-shadow: 0 0 0 2px rgba(255,255,255,0.08), 0 0 18px rgba(255,255,255,0.08); }
.badge.done { opacity: 0.96; }
.badge-post { border-color: rgba(120,170,255,0.35); background: rgba(60,120,255,0.12); }
.badge-post .dot { background: rgba(120,170,255,0.95); }
.badge-conc { border-color: rgba(170,120,255,0.35); background: rgba(150,80,255,0.12); }
.badge-conc .dot { background: rgba(180,120,255,0.95); }
.badge-inst { border-color: rgba(255,180,90,0.38); background: rgba(255,140,0,0.12); }
.badge-inst .dot { background: rgba(255,180,90,0.98); }
.badge-dec { border-color: rgba(0,200,83,0.40); background: rgba(0,200,83,0.12); }
.badge-dec .dot { background: rgba(0,200,83,0.98); }

/* Timeline estilizada */
.timeline { position: relative; margin: 10px 0 0 0; padding-left: 18px; }
.timeline:before {
  content:""; position:absolute; left: 7px; top: 6px; bottom: 6px;
  width: 2px; background: rgba(255,255,255,0.14);
}
.tl-item { position: relative; margin: 0 0 14px 0; }
.tl-item:before {
  content:""; position:absolute; left: -14px; top: 3px;
  width: 12px; height: 12px; border-radius: 50%;
  background: rgba(255,255,255,0.18);
  border: 1px solid rgba(255,255,255,0.22);
}
.tl-item.done:before { background: rgba(0,200,83,0.22); border-color: rgba(0,200,83,0.55); }
.tl-title { color: rgba(255,255,255,0.92); font-weight: 800; }
.tl-meta { color: rgba(255,255,255,0.70); font-size: 0.90rem; }
.tl-check { color: rgba(0,200,83,0.95); margin-right: 6px; }
/* Fade-in entre abas (0.5s) */
.fade-in { animation: fadeIn 0.5s ease-in; }
@keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }

/* Page fade (conteúdo central) ao trocar páginas/abas */
[data-testid="stAppViewContainer"] .block-container {
  animation: fadeIn 0.5s ease-in;
}
/* Hover nas cartas de prova */
.carta-prova:hover {
  transform: scale(1.03);
  box-shadow:
    0 10px 30px rgba(0,0,0,0.35),
    0 0 22px rgba(0,200,83,0.22),
    0 0 48px rgba(0,255,200,0.10);
  transition: all 0.20s ease;
}
.carta-prova { border-radius: 10px; padding: 14px; margin: 8px 0; background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.1); transition: all 0.2s ease; }

/* Neon frame for Mesa de Duelo */
.carta-neon {
  border-radius: 14px;
  padding: 14px 12px;
  margin: 6px 0;
  background: radial-gradient(circle at top left, rgba(64,128,204,0.14), transparent 55%) rgba(10,12,18,0.96);
  border: 1px solid rgba(201,162,39,0.55);
  box-shadow:
    0 0 14px rgba(201,162,39,0.25),
    0 0 32px rgba(64,128,204,0.18);
}
.carta-neon-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 4px;
}
.carta-neon-title {
  font-family: 'Cinzel', serif;
  font-size: 0.80rem;
  text-transform: uppercase;
  letter-spacing: 0.10em;
}
.carta-neon-body {
  font-size: 0.78rem;
  color: rgba(230,235,245,0.88);
}
.carta-selo-protocolo {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 6px;
  border-radius: 999px;
  background: rgba(0,200,83,0.08);
  border: 1px solid rgba(0,200,83,0.55);
  font-size: 0.65rem;
  text-transform: uppercase;
  letter-spacing: 0.10em;
}

/* Pulse red para Prova Armadilha */
.pulse-red {
  animation: pulseRed 1.2s ease-in-out infinite;
  box-shadow:
    0 0 14px rgba(204,51,51,0.45),
    0 0 30px rgba(204,51,51,0.25);
}
@keyframes pulseRed {
  0% { box-shadow: 0 0 8px rgba(204,51,51,0.30); border-color: rgba(204,51,51,0.55); }
  50% { box-shadow: 0 0 20px rgba(204,51,51,0.65); border-color: rgba(255,102,102,0.80); }
  100% { box-shadow: 0 0 8px rgba(204,51,51,0.30); border-color: rgba(204,51,51,0.55); }
}

/* Botão pulsando enquanto "assina" */
.btn-pulse .stButton > button {
  animation: pulseSign 0.9s ease-in-out infinite;
  border-color: rgba(255,215,0,0.35) !important;
  box-shadow: 0 0 0 2px rgba(255,215,0,0.10), 0 0 22px rgba(255,215,0,0.18);
}
@keyframes pulseSign {
  0% { transform: scale(1.00); filter: brightness(1.00); }
  50% { transform: scale(1.02); filter: brightness(1.08); }
  100% { transform: scale(1.00); filter: brightness(1.00); }
}

/* Toast: animação slide-in */
[data-testid="stToast"] {
  animation: toastIn 0.35s ease-out;
}
@keyframes toastIn {
  from { transform: translateX(14px); opacity: 0; }
  to { transform: translateX(0); opacity: 1; }
}
/* Efeito Typing para Selo de Autenticidade */
.typing-seal {
  overflow: hidden;
  white-space: nowrap;
  border-right: 2px solid rgba(255,215,0,0.75);
  animation: typing 2s steps(30), blink 0.5s step-end infinite;
  display: inline-block;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Cascadia Mono", "Courier New", monospace;
  color: var(--gold);
  text-shadow: 0 0 14px rgba(255,215,0,0.55), 0 0 24px rgba(0,255,200,0.12);
}
@keyframes typing { from { width: 0; } to { width: 100%; } }
@keyframes blink { 50% { border-color: transparent; } }
/* Papel Timbrado Digital: fundo levemente diferenciado do editor */
.papel-timbrado { background: linear-gradient(180deg, #faf8f5 0%, #f5f2eb 100%); border: 1px solid #e0dcd4; border-radius: 10px; padding: 16px; box-shadow: inset 0 0 0 1px rgba(0,0,0,0.04); }
.papel-timbrado textarea, .editor-timbrado textarea { background: #faf8f5 !important; border: 1px solid #e0dcd4; }
.editor-timbrado { padding: 12px; border-radius: 10px; background: linear-gradient(180deg, #faf8f5 0%, #f5f2eb 100%); border: 1px solid #e0dcd4; }
/* Selo dourado Mestre Conciliador */
.selo-mestre { color: #d4af37; text-shadow: 0 0 12px rgba(212,175,55,0.7); font-weight: 700; }
/* Selo Vitória Judicial */
.selo-vitoria { color: #00c853; text-shadow: 0 0 14px rgba(0,200,83,0.6); font-weight: 700; font-size: 1.1em; }
/* Selo LGPD */
.selo-lgpd { color: #00c853; text-shadow: 0 0 12px rgba(0,200,83,0.75); font-weight: 800; }
/* Ícones estratégicos nas abas */
.aba-icon { font-size: 1.2em; }
/* Correção visual: esconder texto técnico de setas internas (".arrow._down") que o Streamlit injeta em alguns headers */
.arrow, ._arrow, ._down {
  display: none !important;
}
</style>
""",
        unsafe_allow_html=True,
    )


def _fmt_dt(v: Any) -> str:
    if not v:
        return "--/--/---- --:--"
    if isinstance(v, str):
        try:
            dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
            return dt.strftime("%d/%m/%Y %H:%M")
        except Exception:
            return v
    return str(v)


# Ingredientes para gerar historinhas aleatórias (caso "Gerar Caso Aleatório")
_NOMES_AUTOR = [
    "Benedito Silva", "Maria de Souza", "João Campos", "Ana Paula Costa", "Carlos Eduardo Lima",
    "Fernanda Oliveira", "Roberto Alves", "Lucia Mendes", "Pedro Henrique", "Catarina Rocha",
]
_EMPRESAS_CUIABA = [
    "RefrigeraMT (ar-condicionado)", "Supermercado Bom Preço CPA", "Loja EletroCenter Cuiabá",
    "Academia FitVida do CPA", "Concessionária de energia", "Operadora de telefonia local",
    "Escola particular Santa Helena", "Plano de saúde Unimed MT", "Banco do usuário",
    "Construtora Mato Grosso", "Loja de móveis Planalto", "Restaurante e delivery",
    "Clínica de estética Centro", "Posto de combustível Av. do CPA", "Imobiliária Bela Vista",
]
_BAIRROS_CUIABA = ["CPA", "Centro", "Bandeirantes", "Santa Rosa", "Porto", "Jardim Itália", "Residencial América", "Altos da Glória"]
_PROBLEMAS_CIVEL = [
    "cobrou valor que já estava pago",
    "entregou produto quebrado e se recusou a trocar",
    "nunca instalou o serviço contratado",
    "cancelou sem aviso e causou prejuízo",
    "cobrou mensalidade após cancelamento",
    "descontou da conta sem autorização",
    "negou cobertura para procedimento essencial",
    "entregou imóvel com infiltração não informada",
    "cobrou em duplicidade pela mesma compra",
    "cortou fornecimento de forma abusiva",
    "ativou serviços que não foram contratados",
    "atrasou meses na entrega do produto",
    "vendeu produto diferente do anunciado",
    "perdeu documentos que comprovavam quitação",
    "negou indenização sem fundamentação",
]
_DESFECHOS_CIVEL = [
    "O autor pleiteia o cumprimento do acordo, devolução de valores e indenização por danos morais.",
    "O autor requer reparação dos danos materiais e morais.",
    "O autor busca a condenação ao cumprimento da obrigação e perdas e danos.",
]

_RÉUS_CRIMINAL = [
    "réu que teria perturbado o sossego com som alto no bairro",
    "réu acusado de vias de fato após discussão em via pública",
    "réu flagrado dirigindo sem habilitação",
    "réu que teria ameaçado a vítima em contexto de vizinhança",
    "réu acusado de furtar o celular da vítima",
    "réu que teria aplicado golpe de estelionato na venda de veículo",
    "réu acusado de caluniar a vítima em rede social",
    "réu que teria utilizado cartão furtado em compras",
]
_LOCAIS_CRIMINAL = ["no CPA", "no Centro de Cuiabá", "na Av. do CPA", "em condomínio no Bandeirantes", "em via pública no Porto"]


def _gerar_historia_caso_civel() -> tuple[str, str]:
    """Gera uma historinha aleatória para caso cível/JEC: (título curto, descrição dos fatos)."""
    nome = random.choice(_NOMES_AUTOR)
    empresa = random.choice(_EMPRESAS_CUIABA)
    bairro = random.choice(_BAIRROS_CUIABA)
    problema = random.choice(_PROBLEMAS_CIVEL)
    desfecho = random.choice(_DESFECHOS_CIVEL)
    titulo = f"Cobrança / Indenização — {empresa.split('(')[0].strip()}"
    desc = (
        f"O autor {nome} alega que, em Cuiabá (bairro {bairro}), a parte contrária ({empresa}) "
        f"{problema}. {desfecho}"
    )
    return titulo, desc


def _gerar_historia_caso_criminal() -> tuple[str, str]:
    """Gera uma historinha aleatória para caso criminal: (título curto, descrição dos fatos)."""
    reu = random.choice(_RÉUS_CRIMINAL)
    local = random.choice(_LOCAIS_CRIMINAL)
    titulo = "Ação penal — infrações em Cuiabá"
    desc = (
        f"O Ministério Público acusa o {reu}, {local}. "
        "Os autos relatam os fatos e as provas coligidas."
    )
    return titulo, desc


FACTOS_CIVEIS: List[str] = [
    "O autor comprou uma TV em Cuiabá e recebeu o produto quebrado, sem solução pela loja.",
    "O autor teve seu nome negativado indevidamente em razão de uma cobrança já paga.",
    "O autor alega que contratou serviço de internet que nunca foi instalado.",
    "O autor afirma que a companhia aérea cancelou o voo sem aviso prévio, causando prejuízos.",
    "O autor relata que pagou um curso on-line que não foi disponibilizado.",
    "O autor diz que o banco realizou descontos em sua conta sem autorização.",
    "O autor sustenta que o condomínio cobrou taxa extraordinária sem aprovação em assembleia.",
    "O autor afirma que o plano de saúde negou cobertura para procedimento essencial.",
    "O autor diz que o veículo zero quilômetro apresentou defeito grave em poucos dias.",
    "O autor relata que a empresa de telefonia cobrou faturas de linha já cancelada.",
    "O autor alega que o imóvel alugado apresentou infiltrações não informadas.",
    "O autor afirma que foi cobrado em duplicidade por uma mesma compra em cartão de crédito.",
    "O autor diz que recebeu produto diferente do anunciado em compra pela internet.",
    "O autor relata que o banco perdeu documentos que comprovavam quitação de dívida.",
    "O autor sustenta que a escola particular cancelou matrícula sem justificativa.",
    "O autor afirma ter sofrido dano moral por atendimento humilhante em agência bancária.",
    "O autor alega que a seguradora recusou pagamento de indenização sem fundamentação.",
    "O autor diz que a concessionária de energia cortou o fornecimento de forma abusiva.",
    "O autor relata atraso excessivo na entrega de imóvel adquirido na planta.",
    "O autor afirma que a operadora de telefonia ativou serviços não contratados.",
]

FACTOS_CRIMINAIS: List[str] = [
    "Perturbação do sossego em Cuiabá: o réu ouve som alto durante a madrugada, incomodando toda a vizinhança.",
    "Perturbação do Sossego no bairro CPA: o réu insiste em som automotivo alto em via pública.",
    "Vias de Fato no Centro de Cuiabá: o réu empurra e agride levemente a vítima após discussão em via pública.",
    "Direção sem Habilitação na Av. do CPA: o réu é flagrado conduzindo veículo sem carteira de motorista.",
    "Desobediência em blitz policial: o réu se recusa a cumprir ordem legal de parada em fiscalização de trânsito.",
    "Ameaça em contexto de vizinhança: o réu promete causar mal injusto e grave à vítima após discussão em Cuiabá.",
    "O réu é acusado de clonar o WhatsApp da vítima para pedir transferências via PIX.",
    "O réu teria subtraído o celular da vítima em via pública durante a madrugada.",
    "O réu é apontado como responsável por estelionato na venda de veículo inexistente.",
    "O réu teria utilizado cartão de crédito furtado em diversas compras on-line.",
    "O réu é acusado de caluniar a vítima em rede social, imputando-lhe crime falso.",
    "O réu supostamente invadiu conta de e-mail da vítima para obter dados sigilosos.",
    "O réu teria recebido valores de fraude bancária em sua conta corrente.",
    "O réu é acusado de subtrair mercadorias de supermercado sem pagamento.",
    "O réu teria criado perfil falso em rede social para aplicar golpes de sorteio.",
    "O réu é apontado como autor de furto de bicicleta em condomínio residencial.",
    "O réu teria utilizado dados da vítima para contratar empréstimos fraudulentos.",
    "O réu é acusado de divulgar falso boletim de ocorrência em nome da vítima.",
    "O réu teria simulado acidente de trânsito para obter vantagem indevida.",
    "O réu é acusado de estelionato em vendas de ingressos para evento inexistente.",
    "O réu teria falsificado comprovante de depósito para liberar mercadoria.",
    "O réu é apontado como responsável por desviar valores de empresa em que trabalhava.",
    "O réu teria criado site falso de comércio eletrônico para aplicar golpes.",
    "O réu é acusado de ameaçar a vítima para não registrar ocorrência policial.",
    "O réu teria usado perfil da vítima para ofender terceiros em rede social.",
    "O réu é acusado de estelionato digital em plataforma de investimentos.",
]

CARTAS_CIVEIS: List[str] = [
    "Nota fiscal de compra",
    "Comprovante de pagamento (PIX)",
    "Print de conversa em aplicativo de mensagens",
    "Extrato bancário detalhado",
    "Contrato de prestação de serviços",
    "Laudo técnico de produto defeituoso",
    "E-mail de reclamação ao fornecedor",
    "Comprovante de protocolo no Procon",
    "Print de anúncio do produto",
    "Recibo de quitação da dívida",
]

CARTAS_CRIMINAIS: List[str] = [
    "Boletim de ocorrência registrado na delegacia",
    "Laudo pericial de aparelho celular",
    "Print de rede social com mensagens suspeitas",
    "Depoimento escrito de testemunha",
    "Relatório de transações bancárias suspeitas",
    "Print de conversas no aplicativo de mensagens",
    "Imagem de câmera de segurança",
    "Laudo de exame grafotécnico",
    "Relatório de autenticação de conta invadida",
    "Print de anúncio fraudulento",
]


def get_perfil(client) -> Optional[Dict[str, Any]]:
    id_jog = get_id_jogador_atual()
    resp = (
        client.table("perfis")
        .select("*")
        .eq(ID_COLUNA_JOGADOR, id_jog)
        .limit(1)
        .execute()
    )
    return resp.data[0] if resp.data else None


def get_ultimo_processo(client) -> Optional[Dict[str, Any]]:
    id_jog = get_id_jogador_atual()
    resp = (
        client.table("processos")
        .select("*")
        .eq("id_jogador", id_jog)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    return resp.data[0] if resp.data else None


def get_processos_do_usuario(client) -> List[Dict[str, Any]]:
    """Lista processos em que o jogador é autor, réu, juiz ou id_jogador."""
    id_jog = get_id_jogador_atual()
    try:
        resp = (
            client.table("processos")
            .select("*")
            .or_(
                f"id_jogador.eq.{id_jog},id_autor.eq.{id_jog},id_reu.eq.{id_jog},id_juiz.eq.{id_jog}"
            )
            .order("created_at", desc=True)
            .execute()
        )
        return resp.data or []
    except Exception:
        resp = (
            client.table("processos")
            .select("*")
            .eq("id_jogador", id_jog)
            .order("created_at", desc=True)
            .execute()
        )
        return resp.data or []


def get_processo_por_id(client, processo_id: str) -> Optional[Dict[str, Any]]:
    resp = client.table("processos").select("*").eq("id", processo_id).limit(1).execute()
    return resp.data[0] if resp.data else None


def get_andamentos(client, processo_id: str) -> List[Dict[str, Any]]:
    resp = (
        client.table("andamentos")
        .select("*")
        .eq("processo_id", processo_id)
        .order("data_hora")
        .execute()
    )
    return resp.data or []


def get_processo_atual(client) -> Optional[Dict[str, Any]]:
    """Processo em foco: selecionado pelo usuário ou o último do jogador."""
    pid = st.session_state.get("processo_selecionado_id")
    if pid:
        p = get_processo_por_id(client, str(pid))
        if p:
            return p
    return get_ultimo_processo(client)


def render_pagina_ranking_produtividade(client) -> None:
    """Página de Ranking de Produtividade (Top 10 jogadores)."""
    st.subheader("🏅 Ranking de Produtividade")

    # Filtro de vara
    col_f1, col_f2 = st.columns([2, 1])
    with col_f1:
        filtro_vara = st.radio(
            "Filtrar por vara",
            ["Geral", "Vara Cível", "Vara Criminal"],
            horizontal=True,
            key="ranking_filtro_vara",
        )
    with col_f2:
        st.caption("Dados provenientes de `usuarios` e `estatisticas_jogos` (Supabase).")

    vara_filter = None
    if filtro_vara == "Vara Cível":
        vara_filter = "CIVEL"
    elif filtro_vara == "Vara Criminal":
        vara_filter = "CRIMINAL"

    try:
        resp_users = client.table("usuarios").select("*").execute()
        usuarios = resp_users.data or []
    except Exception as e:
        st.error(f"Erro ao carregar usuários do Supabase: {e}")
        return

    try:
        resp_stats = client.table("estatisticas_jogos").select("*").execute()
        stats = resp_stats.data or []
    except Exception:
        stats = []

    stats_por_jogador: Dict[int, Dict[str, Any]] = {}
    for row in stats:
        try:
            jid = int(row.get("id_jogador") or row.get("id_usuario") or 0)
        except Exception:
            continue
        if not jid:
            continue
        stats_por_jogador[jid] = row

    linhas: List[Dict[str, Any]] = []
    for u in usuarios:
        try:
            jid = int(u.get("id_jogador") or u.get("id") or 0)
        except Exception:
            continue
        if not jid:
            continue
        vara_u = (u.get("vara") or u.get("competencia") or "").upper()
        if vara_filter == "CIVEL" and "CIVEL" not in vara_u:
            continue
        if vara_filter == "CRIMINAL" and "CRIM" not in vara_u:
            continue

        s = stats_por_jogador.get(jid, {})
        nome = u.get("nome_completo") or u.get("nome") or f"Jogador {jid}"
        cargo = u.get("cargo") or "Estagiário"

        moedas = float(
            s.get("moedas_acumuladas")
            or s.get("honorarios_moedas")
            or u.get("honorarios_moedas")
            or 0
        )
        xp = int(s.get("xp_total") or u.get("xp_total") or 0)

        # Processos encerrados na semana e score de autenticidade médio
        proc_semana = int(s.get("processos_encerrados_semana") or 0)
        score_aut = float(s.get("score_autenticidade_medio") or 0.0)

        # Eficiência em % (meta: 5 processos na semana)
        alvo = 5
        eficiencia = min(100.0, max(0.0, (proc_semana / alvo) * 100.0)) if alvo > 0 else 0.0

        linhas.append(
            {
                "id_jogador": jid,
                "nome": nome,
                "cargo": cargo,
                "vara": vara_u or "GERAL",
                "eficiencia": eficiencia,
                "moedas": moedas,
                "xp": xp,
                "processos_semana": proc_semana,
                "score_aut": score_aut,
            }
        )

    if not linhas:
        st.info("Nenhum dado de produtividade encontrado para o filtro selecionado.")
        return

    linhas.sort(key=lambda r: (r["eficiencia"], r["moedas"] + r["xp"]), reverse=True)
    top10 = linhas[:10]

    # Monta tabela final com medalhas e selo
    tabela: List[Dict[str, Any]] = []
    for idx, r in enumerate(top10):
        pos = idx + 1
        if idx == 0:
            pos_str = "🥇"
        elif idx == 1:
            pos_str = "🥈"
        elif idx == 2:
            pos_str = "🥉"
        else:
            pos_str = str(pos)

        selo = ""
        if r["processos_semana"] >= 5 and r["score_aut"] >= 80.0:
            selo = "⭐ Produtividade Ouro"

        tabela.append(
            {
                "Posição": pos_str,
                "Perfil": f"{r['nome']} (ID {r['id_jogador']})",
                "Cargo": r["cargo"],
                "Vara": "Vara Cível" if "CIVEL" in r["vara"] else "Vara Criminal" if "CRIM" in r["vara"] else "Geral",
                "Eficiência (%)": round(r["eficiencia"], 1),
                "Moedas": round(r["moedas"], 0),
                "XP": r["xp"],
                "Selo": selo,
            }
        )

    st.dataframe(tabela, use_container_width=True, hide_index=True)


def render_pagina_monitor_metas_cnj(client) -> None:
    """📊 Monitor de Metas (CNJ) — exclusivo para user_id 6224. Exibe view ranking_produtividade_bi e gráfico Top 5 Assertividade."""
    st.subheader("📊 Monitor de Metas (CNJ)")
    st.caption("Relatório dinâmico de produtividade (Metas CNJ). Atualizado a cada nova sentença ou acordo homologado.")
    try:
        resp = client.table("ranking_produtividade_bi").select("*").execute()
        rows = resp.data or []
    except Exception as e:
        st.warning(f"View ranking_produtividade_bi não disponível ou sem permissão: {e}. Rode a migration 023 no Supabase.")
        rows = []
    if not rows:
        st.info("Nenhum dado de ranking carregado. Execute a migration 023 e confira a view ranking_produtividade_bi.")
        return
    import pandas as pd
    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)
    col_assert = "taxa_assertividade"
    if col_assert in df.columns and len(df) > 0:
        top5 = df.head(5)
        try:
            import plotly.express as px
            fig = px.bar(
                top5,
                x="nome",
                y=col_assert,
                title="Taxa de Assertividade — Top 5 jogadores",
                labels={"nome": "Jogador", "taxa_assertividade": "Taxa de Assertividade (%)"},
                text_auto=".1f",
            )
            fig.update_layout(xaxis_tickangle=-45)
            st.plotly_chart(fig, use_container_width=True)
        except Exception as ex:
            st.bar_chart(top5.set_index("nome")[[col_assert]])


def render_pagina_home(client) -> None:
    """Home em layout de dashboard (inspirado no design do Lovable)."""
    perfil = get_perfil(client)
    processos = get_processos_do_usuario(client)

    col_esq, col_meio, col_dir = st.columns([3, 4, 3])

    # Coluna esquerda: Perfil + Ações rápidas
    with col_esq:
        with st.container():
            st.markdown("#### 👤 Perfil")
            if perfil:
                nome = perfil.get("nome_completo") or "Jogador"
                cargo = perfil.get("cargo") or "Estagiário"
                saldo = float(perfil.get("honorarios_moedas", 0) or 0)
                xp = int(perfil.get("xp_total", 0) or 0)
                id_jog = get_id_jogador_atual()
                st.markdown(
                    f"""
<div class="card surface-elevated glow-gold" style="padding:1rem; margin-bottom:0.75rem;">
  <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.5rem;">
    <div>
      <div class="label">Jogador</div>
      <div class="text-gold-gradient" style="font-size:1.1rem; font-weight:700;">{nome}</div>
      <div style="font-size:0.8rem; color:var(--muted-foreground);">ID {id_jog} • {cargo}</div>
    </div>
  </div>
  <div style="margin-top:0.75rem;">
    <div class="label">XP</div>
    <div class="xp-bar">
      <div class="xp-bar-fill" style="width:{min(100, xp)}%;"></div>
    </div>
    <div style="font-size:0.75rem; margin-top:0.15rem;">{xp} / 100 XP</div>
  </div>
  <div style="margin-top:0.75rem;">
    <div class="label">Honorários</div>
    <div style="font-size:1rem; font-weight:600;">{saldo:,.0f} moedas</div>
  </div>
</div>
""",
                    unsafe_allow_html=True,
                )
            else:
                st.info("Nenhum perfil encontrado. Use o cadastro inicial para criar seu jogador.")

        with st.container():
            st.markdown("#### ⚔️ Ações rápidas")
            b1, b2, b3 = st.columns(3)
            with b1:
                if st.button("Audiência", key="home_btn_aud"):
                    st.session_state["pagina"] = "🎧 Lobby de Audiências"
                    st.rerun()
            with b2:
                if st.button("Novo caso", key="home_btn_novo"):
                    st.session_state["pagina"] = "⚖️ Processo Atual"
                    st.rerun()
            with b3:
                if st.button("Incidente", key="home_btn_inc"):
                    st.session_state["pagina"] = "⚖️ Processo Atual"
                    st.rerun()

    # Coluna do meio: processos
    with col_meio:
        st.markdown("#### 📂 Processos")
        if not processos:
            st.info("Você ainda não tem processos. Use **Novo processo** na sidebar para começar.")
        else:
            for p in processos[:5]:
                pid = p.get("id")
                num = p.get("numero_processo") or str(pid)
                assunto = (p.get("caso_descricao") or p.get("tema") or "Processo")[:80]
                status = (p.get("status") or "ABERTO")[:40]
                valor = float(p.get("valor_causa", 0) or 0)
                st.markdown(
                    f"""
<div class="card surface-elevated animate-slide-in" style="padding:0.75rem; margin-bottom:0.5rem;">
  <div style="display:flex; justify-content:space-between; align-items:center;">
    <div>
      <div class="label">Processo</div>
      <div style="font-weight:600;">{num}</div>
      <div style="font-size:0.85rem; color:var(--muted-foreground);">{assunto}</div>
      <div style="font-size:0.8rem; margin-top:0.25rem;">Status: <strong>{status}</strong> • Valor: {valor:,.0f} moedas</div>
    </div>
    <form action="#" method="post">
      <!-- placeholder para manter layout, o botão real é do Streamlit -->
    </form>
  </div>
</div>
""",
                    unsafe_allow_html=True,
                )
                if st.button("Abrir", key=f"home_abrir_{pid}", use_container_width=True):
                    st.session_state["processo_selecionado_id"] = pid
                    st.session_state["pagina"] = "⚖️ Processo Atual"
                    st.rerun()
        st.caption("Use **Meus Processos** para ver a lista completa.")

    # Coluna direita: painel de audiência
    with col_dir:
        st.markdown("#### 🎧 Audiência")
        st.markdown(
            """
<div class="card surface-elevated" style="padding:0.75rem; min-height:160px;">
  <div class="label">Pergunte às Testemunhas / Peritos</div>
  <p style="font-size:0.85rem; color:var(--muted-foreground);">
    Selecione um processo em <strong>Processo Atual</strong> para habilitar o chat de audiência,
    baseado nas Cartas de Prova do caso.
  </p>
</div>
""",
            unsafe_allow_html=True,
        )


def render_pagina_meus_processos(client) -> None:
    st.subheader("📂 Meus Processos")
    processos = get_processos_do_usuario(client)
    if not processos:
        st.info("Nenhum processo. Crie um novo pela sidebar.")
        return

    # Tabela no estilo design system (Lista de Processos)
    header_html = """
<div class="card overflow-hidden">
  <div class="table-wrapper">
    <table>
      <thead>
        <tr>
          <th>Processo</th>
          <th>Vara / Rito</th>
          <th>Status</th>
          <th>Dono da vez</th>
          <th>Ação</th>
        </tr>
      </thead>
      <tbody>
"""
    rows_html = []
    for p in processos:
        pid = p.get("id")
        num = p.get("numero_processo") or str(pid)
        assunto = (p.get("caso_descricao") or p.get("tema") or "Processo")
        status = (p.get("status") or "ABERTO").upper()
        dono = p.get("dono_da_vez") or "-"
        rito = (p.get("rito") or p.get("competencia") or "CIVEL") or "CIVEL"
        vara = p.get("vara") or rito
        badge_class = "badge-muted"
        if "AUDIENCIA" in status or "INSTRU" in status:
            badge_class = "badge-justice"
        elif "SENTEN" in status or "TRANSITADO" in status or "EXECU" in status:
            badge_class = "badge-gold"

        rows_html.append(
            f"""
        <tr>
          <td>
            <div class="font-display font-semibold text-sm">{num}</div>
            <div class="text-xs text-muted">{assunto}</div>
          </td>
          <td class="text-sm">{vara}</td>
          <td><span class="badge {badge_class}">{status}</span></td>
          <td class="text-sm">{dono}</td>
          <td class="text-sm">
            <!-- botão real é renderizado pelo Streamlit logo abaixo -->
            <span class="text-gold">Abrir</span>
          </td>
        </tr>
"""
        )

    footer_html = """
      </tbody>
    </table>
  </div>
</div>
"""
    st.markdown(header_html + "".join(rows_html) + footer_html, unsafe_allow_html=True)

    # Botões reais para abrir (um por processo, alinhados por índice)
    for p in processos:
        pid = p.get("id")
        if st.button(f"Abrir {p.get('numero_processo') or pid}", key=f"meus_abrir_{pid}", use_container_width=True):
            st.session_state["processo_selecionado_id"] = pid
            st.session_state["pagina"] = "⚖️ Processo Atual"
            st.rerun()

    st.caption("Ao clicar em **Abrir**, a página **Processo Atual** será carregada com este processo.")


def render_pagina_regras() -> None:
    st.subheader("📜 Regras e Ajuda")
    st.markdown("""
- **Motor 70/15/15:** Honorários (70%), XP (15%), Multas/Preclusão (15%).
- **Prazo 72h (Art. 223 CPC / Art. 798 CPP):** Após o último movimento, o dono da vez tem 72 horas; caso contrário, preclusão (multa + perda da vez).
- **Fases:** Postulatória → Instrutória → Decisória → Recursal → Executiva (conforme rito).
- **Fundamentação Legal:** Use o dropdown para inserir artigos no início da petição; confirmação dá bônus 10% XP/moedas.
- **Termo de Audiência:** Homologação de acordo gera valor, 800 honorários (Art. 334 CPC), Selo Mestre no 5º acordo.
- **Recurso Inominado:** Prazo 10 dias, preparo 500 moedas, efeito suspensivo; decisão da Turma (Mantida/Reformada).
- **Certidão de Trânsito:** Emitida automaticamente 72h após a sentença sem recurso, ou manualmente na fase executiva.
- **Níveis:** A cada 500 XP sobe de cargo (Junior → Pleno → Sênior → Sócio); limite de processos simultâneos aumenta (1 → 2 → 3 → 4).
- **Evolução de Carreira:** Só há evolução real na carreira (XP, cargo, limite de processos) quando os participantes são definidos por **sorteio aleatório**. Se a partida for combinada entre amigos no modo **“Com amigo (online)”**, o sistema considera como jogo amistoso/treino e **não conta para evolução de carreira**.
    """)


def render_pagina_meu_perfil(client) -> None:
    """Tela com tudo sobre o jogador: perfil completo, resumo de processos e KPIs (estilo design system)."""
    st.subheader("👤 Meu Perfil")
    id_jog = get_id_jogador_atual()
    perfil = get_perfil(client)

    if not perfil:
        st.warning("Perfil não encontrado no Supabase para o ID atual. Crie ou vincule um perfil (ex.: id_jogador = {}).".format(id_jog))
        st.caption("Na tabela **perfis**, insira uma linha com id_jogador = seu ID ou use o seed na sidebar.")
        return

    nome = perfil.get("nome_completo") or "—"
    cargo = perfil.get("cargo") or "—"
    saldo = float(perfil.get("honorarios_moedas", 0) or 0)
    xp = int(perfil.get("xp_total", 0) or 0)
    tipo_ass = perfil.get("tipo_assinatura") or "Gratuito"
    acoes = int(perfil.get("acoes_concluidas", 0) or 0)
    limite_proc = int(perfil.get("limite_processos_simultaneos", 1) or 1)
    acordos_seq = int(perfil.get("acordos_consecutivos", 0) or 0)
    mestre = bool(perfil.get("is_master_conciliador"))
    reu_reinc = bool(perfil.get("reu_reincidente"))
    ultimos_9099 = int(perfil.get("ultimos_beneficios_9099", 0) or 0)

    col_esq, col_dir = st.columns([2, 3])

    # Coluna esquerda: Player Card no estilo design system
    with col_esq:
        st.markdown(
            f"""
<div class="card glow-gold p-4" style="margin-bottom:1rem;">
  <div class="flex items-center gap-3">
    <div class="avatar avatar-lg">ID</div>
    <div>
      <h3 class="font-display font-semibold text-sm" style="margin: 0;">
        <span class="text-gold-gradient">{nome}</span>
      </h3>
      <span class="badge badge-muted mt-1">{cargo} — ID {id_jog}</span>
    </div>
  </div>
  <div class="mt-3">
    <div class="flex justify-between mb-1">
      <span class="text-xs text-muted">XP Total</span>
      <span class="text-xs text-muted">{xp} XP</span>
    </div>
    <div class="xp-bar">
      <div class="xp-bar-fill" style="width:{min(100, xp)}%;"></div>
    </div>
  </div>
  <div class="separator-gold mt-3 mb-3"></div>
  <div class="grid grid-cols-3 gap-2" style="text-align: center;">
    <div>
      <div style="font-family: 'Cinzel', serif; font-weight: 700; color: var(--gold);">{saldo:,.0f}</div>
      <div class="text-xs text-muted">Honorários</div>
    </div>
    <div>
      <div style="font-family: 'Cinzel', serif; font-weight: 700; color: var(--gold);">{acoes}</div>
      <div class="text-xs text-muted">Ações</div>
    </div>
    <div>
      <div style="font-family: 'Cinzel', serif; font-weight: 700; color: var(--gold);">{limite_proc}</div>
      <div class="text-xs text-muted">Limite Proc.</div>
    </div>
  </div>
</div>
""",
            unsafe_allow_html=True,
        )

        # Ações rápidas do perfil
        st.markdown(
            """
<div class="demo-section-title" style="margin-bottom:0.5rem;">Ações Rápidas</div>
""",
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Atualizar dados", key="perfil_atualizar", use_container_width=True):
                st.toast("Em breve: edição direta do perfil.", icon="ℹ️")
        with c2:
            if st.button("Ver KPIs", key="perfil_kpis", use_container_width=True):
                st.toast("Role a página para ver os KPIs de auditoria.", icon="📈")

    # Coluna direita: formulário/resumo detalhado + stats
    with col_dir:
        st.markdown(
            f"""
<div class="card p-6">
  <h3 class="font-display font-bold text-lg mb-4" style="margin-top:0;">
    <span class="text-gold-gradient">Dados do Perfil</span>
  </h3>
</div>
""",
            unsafe_allow_html=True,
        )
        # Usamos os componentes nativos do Streamlit dentro, mantendo o visual geral
        with st.container():
            st.markdown("#### Informações básicas")
            col_n1, col_n2 = st.columns(2)
            with col_n1:
                st.text_input("Nome completo", value=nome, disabled=True)
            with col_n2:
                st.text_input("Cargo", value=cargo, disabled=True)
            col_h1, col_h2 = st.columns(2)
            with col_h1:
                st.number_input("XP Total", value=xp, disabled=True)
            with col_h2:
                st.number_input("Honorários (moedas)", value=saldo, disabled=True)

    nivel = max(0, xp // 500)
    prox_xp = (nivel + 1) * 500
    base = nivel * 500
    frac = 1.0 if prox_xp == base else (xp - base) / max(1, prox_xp - base)
    st.markdown("### 📈 Progressão de carreira")
    st.caption(f"Nível **{nivel}** → próximo em **{prox_xp}** XP")
    st.progress(min(1.0, max(0.0, float(frac))))

    processos = get_processos_do_usuario(client)
    como_autor = sum(1 for p in processos if int(p.get("id_autor") or -1) == id_jog)
    como_reu = sum(1 for p in processos if int(p.get("id_reu") or -2) == id_jog)
    st.markdown("---")
    st.markdown("### 📊 Resumo de processos")
    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric("Total (seus)", len(processos))
    with c2:
        st.metric("Como autor", como_autor)
    with c3:
        st.metric("Como réu", como_reu)

    with st.expander("📋 Todos os dados do perfil (banco)", expanded=False):
        chaves = sorted([k for k in perfil.keys() if not k.startswith("_")])
        linhas = []
        for k in chaves:
            v = perfil.get(k)
            if v is None:
                v = "—"
            elif isinstance(v, bool):
                v = "Sim" if v else "Não"
            linhas.append(f"- **{k}:** {v}")
        st.markdown("\n".join(linhas))

    try:
        kpis = get_kpis_auditoria(id_jog, client)
        if kpis.get("acesso") == "ok":
            st.markdown("---")
            st.markdown("### 📈 KPIs de auditoria (acesso exclusivo)")
            st.metric("Total de processos (sistema)", kpis.get("total_processos", 0))
            st.metric("Encerrados por acordo", kpis.get("encerrados_por_acordo", 0))
            st.metric("Taxa de conciliação (%)", f"{kpis.get('taxa_conciliacao_percent', 0):.1f}")
    except Exception:
        pass


def render_pagina_audiencia(
    client, processo: Dict[str, Any], perfil: Optional[Dict[str, Any]]
) -> None:
    st.subheader("🎧 Audiência")
    st.markdown("Sala de **Conciliação** e **Instrução e Julgamento**.")
    rito = (processo.get("rito") or processo.get("competencia") or "CIVEL").upper()
    is_civel = rito in (RITO_CIVEL, RITO_JEC)
    card_class = "card-civel" if is_civel else "card-criminal"
    assunto = processo.get("caso_descricao") or "Processo"
    st.markdown(
        f'<div class="fade-in {card_class}"><strong>Processo em audiência:</strong> {assunto}</div>',
        unsafe_allow_html=True,
    )
    # Audiência: bloco direto (sem expander) para evitar problemas visuais com setas
    st.markdown("#### 📜 Homologar Termo de Conciliação")
    st.caption("Valor do acordo, 800 honorários (Art. 334 CPC), Selo Mestre no 5º acordo, XP dobrado na 1ª audiência.")
    valor_acordo_termo = st.number_input(
        "Valor do acordo (moedas)",
        min_value=0.0,
        value=500.0,
        step=50.0,
        key="aud_valor_acordo",
    )
    primeira_audiencia = st.checkbox(
        "Acordo na primeira audiência (dobra XP)",
        value=True,
        key="aud_primeira",
    )
    if st.button("Assinar Termo e Homologar Acordo", key="btn_aud_termo"):
        id_autor = processo.get("id_autor") or ID_JOGADOR
        id_reu = processo.get("id_reu") or -1
        try:
            res = processar_termo_audiencia(
                str(processo["id"]),
                int(id_autor),
                int(id_reu),
                float(valor_acordo_termo),
                ID_JOGADOR,
                primeira_audiencia,
                client,
            )
            st.success(
                f"Termo homologado. Transferido {res['valor_transferido']} moedas. "
                f"+{res['honorarios_conciliador']} honorários. Acordos consecutivos: {res['acordos_consecutivos']}."
            )
            if res.get("is_master_conciliador"):
                st.balloons()
                st.markdown(
                    '<p class="selo-mestre">🏅 Selo Mestre da Conciliação!</p>',
                    unsafe_allow_html=True,
                )
            st.rerun()
        except Exception as e:
            st.error(str(e))
    st.markdown("#### 📎 Instrução — Cartas de Prova")
    cartas = processo.get("cartas_de_prova") or []
    if not cartas:
        st.write("Nenhuma carta de prova neste processo.")
    else:
        for i, c in enumerate(cartas[:3]):
            st.caption(f"Carta {i+1}: {c.get('descricao', 'Prova')}" + (" ⚠️ Armadilha" if c.get("armadilha") else ""))

    st.markdown("---")
    st.subheader("💬 Chat da Sala")
    sala_code = st.session_state.get("sala_code") or processo.get("sala_code")
    if not sala_code:
        st.info("Entre em uma sala pela sidebar para habilitar chat em tempo real.")
        return

    # Auto-refresh do chat desativado para evitar "piscar" constante na tela.
    # (Quando quiser reativar tempo real, basta recolocar o st_autorefresh aqui.)
    auto = st.checkbox("Atualizar automaticamente (2s)", value=False, key="chat_auto_refresh")

    # Carregar mensagens recentes
    try:
        msgs = (
            client.table("chat_mensagens")
            .select("*")
            .eq("sala_code", sala_code)
            .order("created_at", desc=False)
            .limit(80)
            .execute()
        ).data or []
    except Exception:
        msgs = []

    for m in msgs[-80:]:
        sid = m.get("sender_id")
        nome = m.get("sender_nome") or f"ID {sid}"
        texto = m.get("mensagem") or ""
        is_me = str(sid) == str(get_id_jogador_atual())
        with st.chat_message("user" if is_me else "assistant"):
            st.markdown(f"**{nome}**\n\n{texto}")

    texto_chat = st.chat_input("Escreva uma mensagem para a sala…")
    if texto_chat:
        try:
            perfil_local = perfil or {}
            nome_local = perfil_local.get("nome_completo") if perfil_local else None
            payload = {
                "sala_code": sala_code,
                "processo_id": processo.get("id"),
                "sender_id": int(get_id_jogador_atual()),
                "sender_nome": (nome_local or f"ID {get_id_jogador_atual()}"),
                "mensagem": texto_chat.strip(),
            }
            client.table("chat_mensagens").insert(payload).execute()
            st.toast("Mensagem enviada.", icon="✅")
            st.rerun()
        except Exception as e:
            st.error(f"Erro ao enviar mensagem: {e}")


def render_timeline_movimentacoes(client, processo_id: str) -> None:
    st.subheader("📑 Movimentações (Timeline)")
    # Auto-refresh da timeline desativado para evitar "piscar" constante na tela.
    auto = st.checkbox("Atualizar automaticamente (3s)", value=False, key=f"mov_auto_{processo_id}")
    movs = get_andamentos(client, processo_id)
    if not movs:
        st.info("Ainda não há movimentações para este processo.")
        return

    # Timeline vertical (mais recente embaixo, como no PJe)
    html = ['<div class="timeline">']
    for m in movs:
        dt = _fmt_dt(m.get("data_hora"))
        mov = (m.get("movimentacao") or "").strip() or "(movimentação sem texto)"
        resp = (m.get("responsavel") or "").strip()
        hash_md5 = (m.get("hash_md5") or "").strip()
        meta = " • ".join([p for p in [dt, resp] if p])
        hash_txt = f"<br/><span class='tl-meta'>MD5: <code>{hash_md5}</code></span>" if hash_md5 else ""
        html.append(
            "<div class='tl-item done'>"
            f"<div class='tl-title'><span class='tl-check'>✅</span>{mov}</div>"
            f"<div class='tl-meta'>{meta}</div>"
            f"{hash_txt}"
            "</div>"
        )
    html.append("</div>")
    st.markdown("\n".join(html), unsafe_allow_html=True)


def main() -> None:
    global ID_JOGADOR
    st.set_page_config(
        page_title="Código de Honra RPG",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    inject_css_visual_law()

    client = get_supabase_client()

    # Tela inicial de boas-vindas: se ainda não há id_jogador na sessão, mostra landing e encerra
    if "id_jogador" not in st.session_state:
        render_tela_inicio(client)
        return

    if "pagina" not in st.session_state:
        st.session_state["pagina"] = "⚖️ Processo Atual"

    st.markdown(
        "<h1 class='text-gold-gradient'>Código de Honra RPG</h1>",
        unsafe_allow_html=True,
    )
    # Bloco 1: Login do jogador + Sala (online) — um único bloco
    with st.sidebar:
        st.markdown(
            '<div class="sidebar-block">'
            '<h4>🔐 Login e Sala</h4></div>',
            unsafe_allow_html=True,
        )
        st.caption("ID do jogador")
        id_input = st.number_input(
            "Seu ID",
            min_value=1,
            step=1,
            value=int(st.session_state.get("id_jogador", ID_JOGADOR)),
            key="login_id_jogador",
            label_visibility="collapsed",
        )
        col_login, _ = st.columns([1, 1])
        with col_login:
            if st.button("✅ Entrar", key="btn_login_trocar"):
                st.session_state["id_jogador"] = int(id_input)
                st.toast(f"Conectado como ID {int(id_input)}", icon="✅")
                st.rerun()

        # Auto-entrar por link: /?sala=ABC123
        sala_from_url = _get_query_sala_code()
        if sala_from_url and st.session_state.get("sala_code") != sala_from_url:
            st.session_state["sala_code"] = sala_from_url
            try:
                client.table("salas").upsert({"code": sala_from_url, "created_by": get_id_jogador_atual()}).execute()
            except Exception:
                pass
            st.toast(f"Entrou na sala {sala_from_url} via link.", icon="🏛️")

        sala_default = str(st.session_state.get("sala_code", "") or "")
        sala_in = st.text_input("Código da sala", value=sala_default, key="sala_code_input", label_visibility="collapsed", placeholder="Código da sala")
        col_entrar, col_criar = st.columns(2)
        with col_entrar:
            if st.button("🏛️ Entrar", key="btn_sala_entrar"):
                code = (sala_in or "").strip().upper()
                if code:
                    st.session_state["sala_code"] = code
                    try:
                        client.table("salas").upsert({"code": code, "created_by": get_id_jogador_atual()}).execute()
                    except Exception:
                        pass
                    st.toast(f"Entrou na sala {code}", icon="🏛️")
                    st.rerun()
        with col_criar:
            if st.button("➕ Criar", key="btn_sala_criar"):
                code = hashlib.md5(f"{get_id_jogador_atual()}|{datetime.utcnow().isoformat()}".encode("utf-8")).hexdigest()[:6].upper()
                st.session_state["sala_code"] = code
                try:
                    client.table("salas").insert({"code": code, "created_by": get_id_jogador_atual()}).execute()
                except Exception:
                    pass
                st.toast(f"Sala criada: {code}", icon="✅")
                st.rerun()

        sala_atual = (st.session_state.get("sala_code") or "").strip().upper()
        if sala_atual:
            st.caption(f"Link: `/?sala={sala_atual}`")
            with st.expander("👥 Jogadores na sala"):
                jogadores = get_jogadores_na_sala(client, sala_atual)
                if not jogadores:
                    st.caption("Sem atividade recente ainda.")
                else:
                    for j in jogadores:
                        st.markdown(f"- **{j.get('nome')}** (`{j.get('id')}`)")

    ID_JOGADOR = get_id_jogador_atual()
    perfil = get_perfil(client)
    # Seed de XP conforme tipo de usuário (Premium/Free) quando ainda está zerado
    if perfil:
        xp_atual = int(perfil.get("xp_total", 0) or 0)
        cargo_atual = (perfil.get("cargo") or "").strip().lower()
        tipo_ass = (perfil.get("tipo_assinatura") or "Gratuito").strip()
        st.session_state["tipo_assinatura"] = tipo_ass
        if xp_atual == 0:
            if "premium" in cargo_atual:
                # opcionalmente já marca como OAB Gold
                try:
                    client.table("perfis").update({"tipo_assinatura": "OAB Gold"}).eq(ID_COLUNA_JOGADOR, ID_JOGADOR).execute()
                    st.session_state["tipo_assinatura"] = "OAB Gold"
                except Exception:
                    pass
                adicionar_xp(ID_JOGADOR, 1000, client)
                st.toast("Perfil Premium detectado: crédito inicial de 1000 XP.", icon="⭐")
            else:
                adicionar_xp(ID_JOGADOR, 100, client)
                st.toast("Perfil Free: crédito inicial de 100 XP.", icon="✨")
            perfil = get_perfil(client)

    # Bloco 2: Perfil — informações do jogador, XP, progressão, Comprar XP, Seja OAB
    with st.sidebar:
        st.markdown(
            '<div class="sidebar-block"><h4>⚖️ Perfil</h4></div>',
            unsafe_allow_html=True,
        )
        if perfil:
            nome = perfil.get("nome_completo") or "Elzio"
            cargo = perfil.get("cargo") or "Junior"
            tipo_ass = st.session_state.get("tipo_assinatura", perfil.get("tipo_assinatura") or "Gratuito")
            saldo = float(perfil.get("honorarios_moedas", 0) or 0)
            xp = int(perfil.get("xp_total", 0) or 0)
            limite_proc = int(perfil.get("limite_processos_simultaneos", 1) or 1)
            st.markdown(
                f"""
<div class="perfil-card">
  <div class="perfil-row">
    <div class="avatar-frame">⚖️</div>
    <div class="perfil-meta">
      <div class="nome">{nome}</div>
      <div class="cargo">⚖️ Advogado — {cargo}</div>
      <div class="id">ID {ID_JOGADOR}</div>
    </div>
  </div>
  <div style="margin-top:10px;">
    <div><strong>Saldo:</strong> <span class="saldo-neon">{saldo:,.1f} moedas</span></div>
    <div><strong>Assinatura:</strong> {tipo_ass}</div>
  </div>
</div>
""",
                unsafe_allow_html=True,
            )
            st.markdown(f"**XP Total:** `{xp}`")
            # Level Up: a cada 500 XP (Junior -> Pleno -> ...)
            nivel = max(0, xp // 500)
            prox = (nivel + 1) * 500
            base = nivel * 500
            frac = 1.0 if prox == base else (xp - base) / max(1, (prox - base))
            st.caption(f"Progressão: **Nível {nivel}** → próximo em `{prox}` XP")
            st.progress(min(1.0, max(0.0, float(frac))))
            st.caption(f"Limite de processos simultâneos: **{limite_proc}**")
            if perfil.get("is_master_conciliador"):
                st.markdown(
                    '<p class="selo-mestre">🏅 Selo Mestre da Conciliação (5 acordos)</p>',
                    unsafe_allow_html=True,
                )
            # Interface de compra de XP (simulação)
            if st.button("🛒 Comprar XP (simulação)", key="btn_comprar_xp"):
                fator = 2 if tipo_ass == "OAB Gold" else 1
                adicionar_xp(ID_JOGADOR, 200 * fator, client)
                st.toast("XP adquirido com sucesso (simulação de pacote de estudos).", icon="🛒")
                st.rerun()
            if st.button("⭐ Seja OAB Gold", key="btn_upgrade_gold"):
                st.session_state["show_upgrade_gold"] = True
        else:
            st.markdown(
                """
<div class="perfil-card">
  <div class="perfil-row">
    <div class="avatar-frame">⚖️</div>
    <div class="perfil-meta">
      <div class="nome">Elzio</div>
      <div class="cargo">⚖️ Advogado — Junior</div>
      <div class="id">ID 6224</div>
    </div>
  </div>
  <div style="margin-top:10px;">
    <div><strong>Saldo:</strong> <span class="saldo-neon">8.300 moedas</span> <span style="opacity:.75">(demo)</span></div>
  </div>
</div>
""",
                unsafe_allow_html=True,
            )
            st.warning("Perfil não encontrado no Supabase.")

        # Bloco 3: Navegação — páginas com botões
        st.markdown(
            '<div class="sidebar-block"><h4>📑 Navegação</h4></div>',
            unsafe_allow_html=True,
        )
        opcoes_nav = [
            ("🏠 Home", "🏠 Home"),
            ("👤 Meu Perfil", "👤 Meu Perfil"),
            ("📂 Meus Processos", "📂 Meus Processos"),
            ("⚖️ Processo Atual", "⚖️ Processo Atual"),
            ("🏅 Ranking Produtividade", "🏅 Ranking Produtividade"),
            ("🎧 Lobby de Audiências", "🎧 Lobby de Audiências"),
            ("📜 Regras", "📜 Regras"),
        ]
        if get_id_jogador_atual() == 6224:
            idx_rank = next(i for i, (_, v) in enumerate(opcoes_nav) if v == "🏅 Ranking Produtividade")
            opcoes_nav.insert(idx_rank + 1, ("📊 Monitor de Metas (CNJ)", "📊 Monitor de Metas (CNJ)"))
        pagina_atual = st.session_state.get("pagina", "⚖️ Processo Atual")
        for label, valor in opcoes_nav:
            if st.button(label, key=f"nav_{valor}", use_container_width=True):
                st.session_state["pagina"] = valor
                st.rerun()
        st.caption(f"Página: **{pagina_atual}**")

        # Bloco 4: Criar novo processo — Modo, Origem, Competência com botões
        st.markdown(
            '<div class="sidebar-block"><h4>📝 Novo processo</h4></div>',
            unsafe_allow_html=True,
        )
        if "modo_partida" not in st.session_state:
            st.session_state["modo_partida"] = "Contra IA (NPC)"
        if "modo_caso" not in st.session_state:
            st.session_state["modo_caso"] = "Gerar Caso Aleatório"
        if "ajuizar_competencia" not in st.session_state:
            st.session_state["ajuizar_competencia"] = "Vara Cível (Justiça Comum)"

        st.caption("Modo")
        col_m1, col_m2 = st.columns(2)
        with col_m1:
            if st.button("🤖 IA (NPC)", key="btn_modo_ia", use_container_width=True):
                st.session_state["modo_partida"] = "Contra IA (NPC)"
                st.rerun()
        with col_m2:
            if st.button("👥 Amigo", key="btn_modo_amigo", use_container_width=True):
                st.session_state["modo_partida"] = "Com amigo (online)"
                st.rerun()
        modo_partida = st.session_state["modo_partida"]
        if modo_partida == "Com amigo (online)":
            st.caption("Partidas amistosas: só treino (sem XP/cargo).")
        id_reu_amigo = None
        if modo_partida == "Com amigo (online)":
            id_reu_amigo = int(
                st.number_input(
                    "ID do amigo (réu)",
                    min_value=1,
                    step=1,
                    value=int(st.session_state.get("id_reu_amigo", 6225)),
                    key="id_reu_amigo",
                )
            )

        st.caption("Origem do caso")
        col_o1, col_o2 = st.columns(2)
        with col_o1:
            if st.button("🎲 Aleatório", key="btn_origem_aleatorio", use_container_width=True):
                st.session_state["modo_caso"] = "Gerar Caso Aleatório"
                st.rerun()
        with col_o2:
            if st.button("📄 Carregar", key="btn_origem_carregar", use_container_width=True):
                st.session_state["modo_caso"] = "Carregar Caso Próprio"
                st.rerun()
        modo_caso = st.session_state["modo_caso"]

        # Hierarquia de Assuntos (TPU/CNJ) — três menus em cascata (Ramo → Sub-área → Assunto)
        with st.container():
            st.caption("Classificação do Assunto (TPU/CNJ)")
            ramos = listar_ramos_assunto()
            ramo_sel = st.selectbox(
                "Ramo do Direito",
                ["(selecione)"] + ramos,
                key="assunto_ramo",
            )
            area_sel = None
            assunto_sel = None
            codigo_cnj_sel = None
            if ramo_sel and ramo_sel != "(selecione)":
                areas = listar_areas_assunto(ramo_sel)
                area_sel = st.selectbox(
                    "Sub-área",
                    ["(selecione)"] + areas,
                    key="assunto_area",
                )
            if area_sel and area_sel != "(selecione)":
                assuntos = listar_assuntos_especificos(ramo_sel, area_sel)  # [(nome, codigo)]
                if assuntos:
                    labels = [f"{nome} (CNJ {codigo})" for nome, codigo in assuntos]
                    idx_escolha = st.selectbox(
                        "Assunto específico",
                        list(range(len(labels))),
                        format_func=lambda i: labels[i],
                        key="assunto_especifico_idx",
                    )
                    assunto_sel, codigo_cnj_sel = assuntos[idx_escolha]
            if codigo_cnj_sel:
                st.markdown(
                    f"**Assunto:** {assunto_sel} **|** **Código:** {codigo_cnj_sel}"
                )
                st.caption("✅ Código CNJ oficial – classificação conforme TPU/CNJ.")
            else:
                st.caption("Selecione Ramo → Sub-área → Assunto para classificar.")

        st.caption("Competência (Unidade Judiciária / Vara)")
        col_c1, col_c2, col_c3 = st.columns(3)
        with col_c1:
            if st.button("⚖️ Cível", key="btn_comp_civel", use_container_width=True):
                st.session_state["ajuizar_competencia"] = "Vara Cível (Justiça Comum)"
                st.rerun()
        with col_c2:
            if st.button("📋 JEC", key="btn_comp_jec", use_container_width=True):
                st.session_state["ajuizar_competencia"] = "Juizado Especial (JEC)"
                st.rerun()
        with col_c3:
            if st.button("🔴 Criminal", key="btn_comp_criminal", use_container_width=True):
                st.session_state["ajuizar_competencia"] = "Vara Criminal"
                st.rerun()
        competencia = st.session_state["ajuizar_competencia"]
        st.caption(f"**{competencia}**")
        # Trava de competência: assunto (Cível/Criminal) x natureza da Vara
        conflito_competencia = False
        competencia_assunto_label = ""
        if ramo_sel and ramo_sel != "(selecione)":
            esperado = COMPETENCIA_POR_RAMO.get(ramo_sel)
            competencia_assunto_label = "Cível" if esperado == "CIVEL" else "Criminal" if esperado == "CRIMINAL" else ""
            if esperado == "CRIMINAL" and competencia != "Vara Criminal":
                conflito_competencia = True
            elif esperado == "CIVEL" and competencia == "Vara Criminal":
                conflito_competencia = True
        if conflito_competencia and competencia_assunto_label:
            st.error(
                f"🚨 **ERRO DE COMPETÊNCIA:** O assunto selecionado pertence à esfera **{competencia_assunto_label}**, "
                f"sendo incompatível com a **{competencia}**. Distribuição bloqueada conforme normas do TJMT."
            )

        salario_minimo = 1412.0
        valor_causa = 1000.0
        decisao_excedente = "Renunciar ao excedente (manter JEC)"
        id_adv_vinc = None
        renuncia_excedente = False
        valor_original = None

        texto_caso_proprio: str = st.session_state.get("texto_caso_proprio", "")
        if modo_caso == "Carregar Caso Próprio":
            st.caption("Você pode subir um arquivo (.txt ou .pdf) ou colar o texto da petição inicial.")
            up_caso = st.file_uploader("Arquivo do caso", type=["txt", "pdf"], key="upload_caso_proprio")
            col_u1, col_u2 = st.columns(2)
            with col_u1:
                if up_caso is not None and st.button("Ler arquivo", key="btn_ler_arquivo_caso"):
                    try:
                        raw = up_caso.read()
                        conteudo_original = ""
                        if up_caso.name.lower().endswith(".pdf"):
                            buffer = io.BytesIO(raw)
                            reader = PdfReader(buffer)
                            for page in reader.pages:
                                try:
                                    conteudo_original += page.extract_text() or ""
                                except Exception:
                                    continue
                        else:
                            conteudo_original = raw.decode("utf-8", errors="replace")

                        texto_anon, houve_anon = anonimizar_texto(conteudo_original)
                        st.session_state["texto_caso_proprio"] = texto_anon
                        texto_caso_proprio = texto_anon

                        # Logs de auditoria LGPD
                        print("[LGPD] Arquivo processado e dados originais destruídos com sucesso. Apenas versão anonimizada persistida no Supabase.")

                        # Destruição explícita dos dados originais em memória
                        try:
                            del raw
                            del conteudo_original
                            if "buffer" in locals():
                                del buffer
                            if "reader" in locals():
                                del reader
                        except Exception:
                            pass
                        gc.collect()

                        try:
                            st.cache_data.clear()
                        except Exception:
                            pass

                        st.success("Caso carregado com sucesso! Os dados reais foram anonimizados conforme a LGPD.")
                        st.markdown(
                            "<p class='selo-lgpd'>LGPD COMPLIANT - Código de Honra RPG</p>",
                            unsafe_allow_html=True,
                        )
                        st.rerun()
                    except Exception as e:
                        st.error(f"Erro ao ler arquivo: {e}")
            with col_u2:
                st.caption("Se preferir, edite/cole abaixo:")
            texto_caso_proprio = st.text_area(
                "Fatos e Fundamentos (caso próprio)",
                value=st.session_state.get("texto_caso_proprio", ""),
                height=200,
                key="texto_caso_proprio_area",
            )
            st.session_state["texto_caso_proprio"] = texto_caso_proprio

            sugestao_rito = sugerir_rito_por_texto(texto_caso_proprio)
            if sugestao_rito == "CRIMINAL":
                st.info("Sugestão automática: **Rito Criminal** (palavras como 'Pena', 'Crime', 'Art. 121' foram detectadas).")
            elif sugestao_rito == "CIVEL":
                st.info("Sugestão automática: **Rito Cível** (palavras como 'Consumidor', 'Danos Morais', 'Indenização' foram detectadas).")

        if competencia == "Juizado Especial (JEC)":
            st.caption("Lei 9.099/95 — no jogo, 1 salário mínimo ≈ 1.412 moedas (ajustável).")
            salario_minimo = float(
                st.number_input(
                    "Salário mínimo (moedas)",
                    min_value=1.0,
                    value=1412.0,
                    step=10.0,
                    key="jec_salario_minimo",
                )
            )
            valor_causa = float(
                st.number_input(
                    "Valor da causa (moedas)",
                    min_value=0.0,
                    value=2000.0,
                    step=100.0,
                    key="jec_valor_causa",
                )
            )
            regra = avaliar_valor_jec(valor_causa, salario_minimo=salario_minimo)
            st.caption(f"Equivalente: **{regra['qtd_sm']:.2f} salários mínimos**.")

            if regra.get("excede_jec"):
                st.warning(
                    "Valor excede o JEC (limite 40 salários mínimos). Deseja renunciar ao excedente ou migrar para Justiça Comum?"
                )
                decisao_excedente = st.radio(
                    "Decisão",
                    ["Renunciar ao excedente (manter JEC)", "Migrar para Justiça Comum (Cível)"],
                    key="jec_excedente_decisao",
                )
                valor_original = valor_causa
                if decisao_excedente.startswith("Renunciar"):
                    renuncia_excedente = True
                    valor_causa = float(regra.get("limite_valor_jec") or (40 * salario_minimo))
                    st.info(f"Valor ajustado para o teto do JEC: **{valor_causa:,.0f} moedas**.")

            regra2 = avaliar_valor_jec(valor_causa, salario_minimo=salario_minimo)
            if regra2.get("advogado_obrigatorio"):
                id_adv_vinc = int(
                    st.number_input(
                        "ID de Advogado vinculado (obrigatório entre 20 e 40 SM)",
                        min_value=1,
                        value=int(ID_JOGADOR),
                        step=1,
                        key="jec_id_adv",
                    )
                )
            else:
                st.caption("Até 20 SM: **advogado opcional** (pode usar Atermação).")

        if st.button(
            "📤 Protocolar Processo",
            type="primary",
            disabled=conflito_competencia,
            help="Bloqueado quando há conflito entre assunto (TPU/CNJ) e competência da Vara." if conflito_competencia else "Criar e distribuir o processo.",
        ):
            st.info("Validando XP e montando o novo processo...")
            # Economia de XP: custo de entrada por Vara
            custo_xp = 0
            if competencia == "Vara Cível (Justiça Comum)" or competencia == "Juizado Especial (JEC)":
                custo_xp = 10
            elif competencia == "Vara Criminal":
                custo_xp = 25

            xp_disponivel = 0
            if perfil:
                xp_disponivel = int(perfil.get("xp_total", 0) or 0)
            if custo_xp > 0 and xp_disponivel < custo_xp:
                st.warning(
                    "XP Insuficiente para esta Vara. Aguarde a recarga ou adquira um Pacote de Estudos.",
                    icon="⚠️",
                )
                return

            id_autor_atual = get_id_jogador_atual()
            id_reu_escolhido = int(id_reu_amigo) if id_reu_amigo else -1  # -1 = NPC IA
            sala_code_atual = (st.session_state.get("sala_code") or "").strip().upper() or None
            texto_inicial_anon = None
            if modo_caso == "Carregar Caso Próprio" and texto_caso_proprio.strip():
                texto_inicial_anon, houve_anon = anonimizar_texto(texto_caso_proprio)
                if houve_anon:
                    st.session_state["texto_caso_proprio"] = texto_inicial_anon
                    st.info(
                        "🔒 LGPD: Seus dados reais foram detectados e anonimizados para garantir a segurança e privacidade do simulador."
                    )
            is_civil = competencia == "Vara Cível (Justiça Comum)" or competencia == "Juizado Especial (JEC)"
            if competencia == "Vara Cível (Justiça Comum)":
                if modo_caso == "Carregar Caso Próprio" and (texto_caso_proprio.strip() or texto_inicial_anon):
                    fonte = texto_inicial_anon or texto_caso_proprio
                    descricao_fato = fonte.strip()[:500]
                    caso_descricao = "Ação Cível de Indenização / Cobrança"
                else:
                    caso_descricao, descricao_fato = _gerar_historia_caso_civel()
                cartas_base = CARTAS_CIVEIS
                competencia_val = "CIVEL"
                rito_novo = "CIVEL"
                valor_causa = 1000.0
            elif competencia == "Juizado Especial (JEC)":
                if modo_caso == "Carregar Caso Próprio" and (texto_caso_proprio.strip() or texto_inicial_anon):
                    fonte = texto_inicial_anon or texto_caso_proprio
                    descricao_fato = fonte.strip()[:500]
                    caso_descricao = "Juizado Especial Cível (Lei 9.099/95)"
                else:
                    caso_descricao, descricao_fato = _gerar_historia_caso_civel()
                cartas_base = CARTAS_CIVEIS
                competencia_val = "JEC"
                rito_novo = "JEC" if decisao_excedente.startswith("Renunciar") else "CIVEL"
            else:
                if modo_caso == "Carregar Caso Próprio" and (texto_caso_proprio.strip() or texto_inicial_anon):
                    fonte = texto_inicial_anon or texto_caso_proprio
                    descricao_fato = fonte.strip()[:500]
                    caso_descricao = "Ação Penal (Vara Criminal)"
                else:
                    caso_descricao, descricao_fato = _gerar_historia_caso_criminal()
                cartas_base = CARTAS_CRIMINAIS
                competencia_val = "CRIMINAL"
                # Filtro JECRIM: infrações de menor potencial ofensivo (até 2 anos) vão para rito sumaríssimo
                menor_potencial = any(
                    chave in (descricao_fato or "").lower()
                    for chave in [
                        "perturbação do sossego",
                        "sossego",
                        "vias de fato",
                        "direção sem habilitação",
                        "sem habilitação",
                        "desobediência",
                        "ameaça",
                    ]
                )
                rito_novo = "JECRIM" if menor_potencial else "CRIMINAL"
                valor_causa = 1000.0

            # 3 cartas temáticas
            cartas_escolhidas = random.sample(cartas_base, k=3)
            cartas_de_prova: List[Dict[str, Any]] = [
                {"tipo": "prova", "armadilha": False, "descricao": d}
                for d in cartas_escolhidas
            ]
            tem_armadilha = False
            if random.random() < 0.20:
                idx = random.randrange(3)
                cartas_de_prova[idx]["armadilha"] = True
                cartas_de_prova[idx]["descricao"] += " (possível inconsis­tência oculta)."
                tem_armadilha = True

            processo_novo: Dict[str, Any] = {
                "id_jogador": id_autor_atual,
                "id_autor": id_autor_atual,
                "id_reu": id_reu_escolhido,
                "caso_descricao": caso_descricao,
                "descricao_fato": descricao_fato[:2000] if descricao_fato else None,
                "valor_causa": float(valor_causa),
                "cartas_de_prova": cartas_de_prova,
                "tem_carta_armadilha": tem_armadilha,
                "status": "ABERTO",
                "rito": rito_novo,
            }
            # Persistir classificação do assunto (se informada)
            if codigo_cnj_sel:
                processo_novo["assunto_cnj_codigo"] = int(codigo_cnj_sel)
                processo_novo["assunto_cnj_texto"] = str(assunto_sel)
                processo_novo["assunto_ramo"] = str(ramo_sel)
                processo_novo["assunto_area"] = str(area_sel)
            if custo_xp > 0:
                processo_novo["xp_custo_entrada"] = float(custo_xp)
            if modo_caso == "Carregar Caso Próprio" and (texto_inicial_anon or texto_caso_proprio.strip()):
                processo_novo["peticao_inicial"] = (texto_inicial_anon or texto_caso_proprio).strip()
            if sala_code_atual:
                processo_novo["sala_code"] = sala_code_atual
            if competencia == "Juizado Especial (JEC)":
                processo_novo["id_advogado_vinculado"] = int(id_adv_vinc) if id_adv_vinc else None
                if valor_original is not None:
                    processo_novo["valor_causa_original"] = float(valor_original)
                processo_novo["renuncia_excedente"] = bool(renuncia_excedente)
            competencia_ok = True
            if ramo_sel and ramo_sel != "(selecione)":
                esperado = COMPETENCIA_POR_RAMO.get(ramo_sel)
                if esperado == "CRIMINAL" and competencia != "Vara Criminal":
                    st.error("Incompatibilidade de competência: assunto de Direito Penal não pode ser distribuído em Vara Cível ou JEC. Ajuste o assunto ou a competência.")
                    competencia_ok = False
                elif esperado == "CIVEL" and competencia == "Vara Criminal":
                    st.error("Incompatibilidade de competência: assunto de Direito Civil não pode ser distribuído em Vara Criminal. Ajuste o assunto ou a competência.")
                    competencia_ok = False
            if competencia_ok:
                try:
                    st.info("Enviando dados para o Supabase e criando o processo...")
                    if custo_xp > 0:
                        adicionar_xp(id_autor_atual, -int(custo_xp), client)
                    resp_ins = client.table("processos").insert(processo_novo).execute()
                    st.success("Processo criado com sucesso. XP de entrada debitado.")
                    st.rerun()
                except Exception as e:
                    msg = str(e)
                    if "PGRST204" in msg and "descricao_fato" in msg:
                        processo_sem_desc = {k: v for k, v in processo_novo.items() if k != "descricao_fato"}
                        try:
                            client.table("processos").insert(processo_sem_desc).execute()
                            st.success("Processo criado com sucesso. XP de entrada debitado.")
                            st.info(
                                "💡 Para gravar a descrição dos fatos no banco, rode no Supabase (SQL Editor): "
                                "`supabase_migrations/019_descricao_fato.sql`"
                            )
                            st.rerun()
                        except Exception as e2:
                            st.error(f"Erro ao criar processo: {e2}")
                    elif "PGRST204" in msg:
                        st.error(
                            "Erro ao criar processo no Supabase (coluna ausente na tabela 'processos'). "
                            "Revise o schema ou rode as migrações SQL antes de jogar.\n\n"
                            f"Detalhe técnico: {msg}"
                        )
                    else:
                        st.error(f"Erro técnico ao criar processo: {msg}")

    pagina = st.session_state.get("pagina", "⚖️ Processo Atual")

    if pagina == "🏠 Home":
        render_pagina_home(client)
        return
    if pagina == "📂 Meus Processos":
        render_pagina_meus_processos(client)
        return
    if pagina == "🏅 Ranking Produtividade":
        render_pagina_ranking_produtividade(client)
        return
    if pagina == "📊 Monitor de Metas (CNJ)":
        render_pagina_monitor_metas_cnj(client)
        return
    if pagina == "🎧 Lobby de Audiências":
        st.subheader("🎧 Lobby de Audiências")
        id_atual = get_id_jogador_atual()
        col_criar, col_entrar = st.columns(2)
        with col_criar:
            if st.button("Criar nova sala", key="btn_lobby_criar"):
                codigo = criar_sala_lobby(client, id_atual)
                if codigo:
                    st.success(f"Sala criada com código: `{codigo}`")
                    st.session_state["codigo_sala_lobby_atual"] = codigo
        with col_entrar:
            codigo_input = st.text_input(
                "Código da sala",
                value=st.session_state.get("codigo_sala_lobby_atual", ""),
                key="lobby_codigo_input",
            )
            if st.button("Entrar na sala", key="btn_lobby_entrar"):
                sala = entrar_na_sala_lobby(client, codigo_input, id_atual)
                if sala:
                    st.session_state["codigo_sala_lobby_atual"] = sala.get("codigo_acesso")
        codigo_atual = st.session_state.get("codigo_sala_lobby_atual")
        if codigo_atual:
            st.markdown(f"**Sala atual:** `{codigo_atual}`")
            # Buscar estado da sala
            sala = entrar_na_sala_lobby(client, codigo_atual, id_atual)
            if sala:
                juiz_id = sala.get("juiz_id")
                adv_id = sala.get("advogado_id")
                reu_id = sala.get("reu_id")
                st.markdown("#### Papéis na sala")
                col_j, col_a, col_r = st.columns(3)
                with col_j:
                    ocupado = juiz_id is not None
                    label = f"Juiz ({juiz_id})" if ocupado else "Assumir como Juiz"
                    if st.button(label, key="btn_papel_juiz", disabled=ocupado):
                        try:
                            client.table("salas_lobby").update({"juiz_id": id_atual}).eq(
                                "codigo_acesso", codigo_atual
                            ).execute()
                            st.rerun()
                        except Exception as e:
                            st.error(f"Erro ao assumir papel: {e}")
                with col_a:
                    ocupado = adv_id is not None
                    label = f"Advogado ({adv_id})" if ocupado else "Assumir como Advogado"
                    if st.button(label, key="btn_papel_adv", disabled=ocupado):
                        try:
                            client.table("salas_lobby").update({"advogado_id": id_atual}).eq(
                                "codigo_acesso", codigo_atual
                            ).execute()
                            st.rerun()
                        except Exception as e:
                            st.error(f"Erro ao assumir papel: {e}")
                with col_r:
                    ocupado = reu_id is not None
                    label = f"Réu ({reu_id})" if ocupado else "Assumir como Réu"
                    if st.button(label, key="btn_papel_reu", disabled=ocupado):
                        try:
                            client.table("salas_lobby").update({"reu_id": id_atual}).eq(
                                "codigo_acesso", codigo_atual
                            ).execute()
                            st.rerun()
                        except Exception as e:
                            st.error(f"Erro ao assumir papel: {e}")
                st.markdown("---")
                if st.button("Iniciar Partida contra IA", key="btn_iniciar_ia"):
                    updates = {}
                    if juiz_id is None:
                        updates["juiz_id"] = -1
                    if adv_id is None:
                        updates["advogado_id"] = -2
                    if reu_id is None:
                        updates["reu_id"] = -3
                    if updates:
                        try:
                            client.table("salas_lobby").update(updates).eq(
                                "codigo_acesso", codigo_atual
                            ).execute()
                            st.success("Papéis vazios preenchidos com bots. Partida pronta para iniciar.")
                        except Exception as e:
                            st.error(f"Erro ao iniciar partida contra IA: {e}")
        return
    if pagina == "📜 Regras":
        render_pagina_regras()
        return
    if pagina == "👤 Meu Perfil":
        render_pagina_meu_perfil(client)
        return
    if pagina == "🎧 Audiência":
        processo_aud = get_processo_atual(client)
        if not processo_aud:
            st.info("Selecione um processo em **Meus Processos** ou crie um novo na sidebar.")
            return
        render_pagina_audiencia(client, processo_aud, perfil)
        return

    # Página "⚖️ Processo Atual"
    processo = get_processo_atual(client)

    if not processo:
        st.info("Nenhum processo encontrado. Crie um na sidebar ou abra um em **Meus Processos**.")
        return

    # Gatilho de Arquivamento: 72h após a sentença sem recurso → certidão automática
    try:
        res_cert = tentar_emitir_certidao_automatica(str(processo["id"]), client)
        if res_cert and res_cert.get("emitida"):
            resp_proc = client.table("processos").select("*").eq("id", processo["id"]).execute()
            if resp_proc.data:
                processo = resp_proc.data[0]
    except Exception:
        pass

    status = (processo.get("status") or "ABERTO").upper()
    # Determinar fase atual (não deixar pular: só a fase atual fica habilitada no menu)
    if "ABERTO" in status or "AGUARDANDO INICIAL" in status or "POSTULAT" in status:
        fase = "postulatoria"
    elif "CONTESTACAO" in status or "CONTESTAÇÃO" in status:
        fase = "instrutoria"
    elif "SENTEN" in status or "CONCLUSO" in status:
        fase = "decisoria"
    elif "RECUR" in status or "APELACAO" in status:
        fase = "recursal"
    elif "TRANSITADO" in status or "EXECU" in status:
        dentro_prazo_rec, _ = verificar_prazo_recurso(processo)
        recurso_interposto = bool(processo.get("recurso_interposto"))
        id_vencedor_sent = processo.get("id_vencedor_sentenca")
        id_jog = get_id_jogador_atual()
        is_vencido = (
            id_vencedor_sent is not None
            and int(id_vencedor_sent) != id_jog
            and (id_jog == processo.get("id_autor") or id_jog == processo.get("id_reu"))
        )
        if recurso_interposto or (is_vencido and dentro_prazo_rec):
            fase = "recursal"
        else:
            fase = "executiva"
    else:
        fase = "postulatoria"

    ABA_POSTULATORIA = "📄 Postulatória"
    ABA_INSTRUTORIA = "🔵 Instrutória"
    ABA_DECISORIA = "⚖️ Decisória"
    ABA_RECURSAL = "🟣 Recursal"
    ABA_EXECUTIVA = "✅ Executiva"
    ABA_MOV = "📑 Movimentações"
    ABA_DOCS = "📎 Documentos/Provas"
    ABA_AUD = "🏛️ Audiência"
    fase_para_aba = {
        "postulatoria": ABA_POSTULATORIA,
        "instrutoria": ABA_INSTRUTORIA,
        "decisoria": ABA_DECISORIA,
        "recursal": ABA_RECURSAL,
        "executiva": ABA_EXECUTIVA,
    }
    aba_fase_atual = fase_para_aba.get(fase, ABA_POSTULATORIA)
    # Menu: só a fase atual + Movimentações, Documentos, Audiência (não pode pular fases)
    abas_disponiveis = [aba_fase_atual, ABA_MOV, ABA_DOCS, ABA_AUD]
    # Key por processo: ao abrir outro processo, a aba volta para a fase (e o Resumo do Caso aparece)
    aba = st.radio(
        "Fase / Página",
        abas_disponiveis,
        horizontal=True,
        label_visibility="collapsed",
        key=f"aba_menu_superior_{processo.get('id')}",
        index=0,
    )

    if aba == ABA_MOV:
        render_timeline_movimentacoes(client, str(processo["id"]))
        return
    if aba == ABA_AUD:
        render_pagina_audiencia(client, processo, perfil)
        return

    # (status já definido acima)
    cartas = processo.get("cartas_de_prova") or []

    # Resumo do Caso em Card (Verde Cível / Vermelho Criminal)
    rito = (processo.get("rito") or processo.get("competencia") or "CIVEL").upper()
    is_civel = rito in (RITO_CIVEL, RITO_JEC)
    card_class = "card-civel" if is_civel else "card-criminal"
    certidao_emitida = bool(processo.get("certidao_transito_emitida"))
    pagamento_liberado = not processo.get("pagamento_congelado")
    andamentos = get_andamentos(client, str(processo.get("id", "")))
    tem_certidao_no_historico = any(
        a.get("movimentacao") and (
            "Certidão" in (a.get("movimentacao") or "")
            or "trânsito" in (a.get("movimentacao") or "").lower()
            or "TRANSITADO" in (a.get("movimentacao") or "")
        )
        for a in andamentos
    )
    mostrar_selo_transitado = certidao_emitida or tem_certidao_no_historico or (
        "TRANSITADO" in status and pagamento_liberado and processo.get("sentenca_em")
    )
    st.subheader("📄 Resumo do Caso")
    assunto = processo.get("caso_descricao") or processo.get("tema") or "Processo"
    # Descrição: do processo (descricao_fato), ou trecho da petição, ou resumo a partir do assunto
    descricao = processo.get("descricao_fato")
    if not descricao and processo.get("peticao_inicial"):
        descricao = (processo.get("peticao_inicial") or "").strip()[:500]
        if len((processo.get("peticao_inicial") or "").strip()) > 500:
            descricao += "..."
    if not descricao:
        descricao = f"Caso: **{assunto}**. (Os fatos constam dos autos.)"
    # Certidão de Antecedentes (consulta rápida de histórico criminal do réu)
    id_reu_hist = int(processo.get("id_reu") or 0)
    col_ant1, col_ant2 = st.columns([1, 3])
    with col_ant1:
        consultar = st.button("Consultar Antecedentes", key="btn_consultar_antecedentes")
        cert = st.button("📄 Gerar Certidão Narrativa", key="btn_gerar_cert_narrativa")
    with col_ant2:
        if consultar and id_reu_hist > 0:
            info_ant = pje_engine.consultar_antecedentes(id_reu_hist, client)
            if info_ant.get("reu_reincidente"):
                st.error("⚠️ POSSUI MAUS ANTECEDENTES (réu reincidente). Transação Penal / benefício 9.099 bloqueado.")
            else:
                usados = info_ant.get("ultimos_beneficios_9099", 0)
                st.info(f"Sem maus antecedentes cadastrados. Benefícios 9.099 usados recentemente: {usados}.")
            bloqueio_9099 = not pode_usar_beneficio_9099(id_reu_hist, client)
            if bloqueio_9099:
                st.caption("🔒 Lei 9.099/95: benefício (Transação Penal / Composição) bloqueado para este réu (reincidência ou 1 a cada 5 processos).")
            else:
                st.caption("✅ Benefício 9.099 disponível para este réu (requisito temporal atendido).")
        if cert and id_reu_hist > 0:
            texto_cert = gerar_certidao_narrativa(id_reu_hist, client=client)
            st.markdown(
                f"<div class='papel-timbrado fade-in'><pre style='white-space:pre-wrap; font-family:inherit;'>{texto_cert}</pre></div>",
                unsafe_allow_html=True,
            )
    selo_badge = ""
    if mostrar_selo_transitado:
        selo_badge = '<p class="selo-vitoria" style="margin-top:8px;">🏛️ TRANSITADO EM JULGADO</p>'
    st.markdown(
        f'<div class="fade-in {card_class}">'
        f'<strong>Assunto:</strong> {assunto}<br/><br/>{descricao}'
        f'{selo_badge}'
        f'</div>',
        unsafe_allow_html=True,
    )
    # Papel do jogador na causa
    id_jog_atual = get_id_jogador_atual()
    papel = "Observador"
    if int(processo.get("id_autor") or -999) == id_jog_atual:
        papel = "Advogado Autor"
    elif int(processo.get("id_reu") or -999) == id_jog_atual:
        papel = "Advogado Réu"
    elif int(processo.get("id_juiz") or -999) == id_jog_atual:
        papel = "Magistrado"
    st.caption(f"Visão atual: **{papel}**")

    # Rito e fases (Motor de Ritos) – modo compacto (apenas se o jogador quiser abrir)
    rito_val = RITO_JEC if rito == "JEC" else RITO_JECRIM if rito == "JECRIM" else RITO_CIVEL if is_civel else RITO_CRIMINAL
    fases = get_fases_por_rito(rito_val)
    with st.expander("🏛️ Fases do rito (Motor de Ritos)", expanded=False):
        for i, f in enumerate(fases, 1):
            st.caption(f"{i}. {f}")

    # Motor de Prazos: banner de 72h (Art. 223 CPC / Art. 798 CPP) baseado no ÚLTIMO MOVIMENTO
    try:
        # aplica automaticamente se expirou (multa + perda da vez)
        res_auto = aplicar_preclusao_automatica_se_expirou(str(processo["id"]), client=client)
        if res_auto and res_auto.get("aplicado"):
            st.warning(f"⏱️ Preclusão aplicada automaticamente. Multa: {res_auto['multa']:.0f} moedas. Bastão passou ao próximo.")
            resp_proc = client.table("processos").select("*").eq("id", processo["id"]).execute()
            if resp_proc.data:
                processo = resp_proc.data[0]
                status = (processo.get("status") or "ABERTO").upper()
    except Exception:
        pass
    ultimo_mov_iso = None
    try:
        ultimo_mov_iso = obter_ultimo_movimento_iso(str(processo["id"]), client=client)
    except Exception:
        ultimo_mov_iso = processo.get("prazo_dono_vez_inicio")
    horas_restantes = calcular_horas_restantes_preclusao_por_movimento(ultimo_mov_iso)
    if horas_restantes is not None:
        artigo_prazo = "Art. 223 CPC" if rito_val in (RITO_CIVEL, RITO_JEC) else "Art. 798 CPP"
        st.markdown(f"**⏳ PRAZO:** Faltam **{horas_restantes:.2f} horas** para a Preclusão ({artigo_prazo}).")
        # Toast (alerta rápido) quando o prazo de 72h estiver acabando
        try:
            if horas_restantes <= 12:
                toast_key = f"toast_prazo_{processo.get('id')}_{int(horas_restantes)}"
                if st.session_state.get("ultimo_toast_prazo") != toast_key:
                    st.toast(
                        f"⏱️ Prazo crítico: faltam {horas_restantes:.1f}h para preclusão ({artigo_prazo}).",
                        icon="⚠️",
                    )
                    st.session_state["ultimo_toast_prazo"] = toast_key
        except Exception:
            pass

    # Status visual da Fase (fase já definida antes do menu para não pular fases)
    st.subheader("📑 Status Atual")
    if fase == "postulatoria":
        st.markdown("🟡 **FASE POSTULATÓRIA - AGUARDANDO INICIAL**")
    elif fase == "instrutoria":
        st.markdown("🔵 **FASE INSTRUTÓRIA - PRAZO PARA O RÉU**")
    elif fase == "decisoria":
        st.markdown("⚖️ **FASE DECISÓRIA - CONCLUSO PARA SENTENÇA**")
    elif fase == "recursal":
        st.markdown("🟣 **FASE RECURSAL**")
    elif fase == "executiva":
        st.markdown("✅ **FASE EXECUTIVA - TRANSITADO EM JULGADO**")
    else:
        st.markdown(f"Status bruto: `{status}`")

    # Stepper premium (badges por fase, com cadeado e tooltip)
    etapas = [
        ("postulatoria", "Postulatória", "Petição inicial, distribuição e primeiros prazos."),
        ("conciliacao", "Conciliação", "Audiência e tentativas de acordo entre as partes."),
        ("instrutoria", "Instrutória", "Produção de provas, depoimentos e documentos."),
        ("decisoria", "Sentença", "Julgamento do mérito e encerramento em 1ª instância."),
    ]
    ordem = [e[0] for e in etapas]
    fase_idx = ordem.index(fase) if fase in ordem else 0
    html_step = ['<div class="stepper">']
    for idx, (cod, rotulo, dica) in enumerate(etapas):
        classes = ["badge"]
        if cod == "postulatoria":
            classes.append("badge-post")
        elif cod == "conciliacao":
            classes.append("badge-conc")
        elif cod == "instrutoria":
            classes.append("badge-inst")
        elif cod == "decisoria":
            classes.append("badge-dec")
        if idx < fase_idx:
            classes.append("done")
        if cod == fase:
            classes.append("current")
        locked = idx > fase_idx
        cadeado = " 🔒" if locked else ""
        html_step.append(
            f'<span class="{" ".join(classes)}" title="{dica}">'
            f'<span class="dot"></span> {rotulo}{cadeado}'
            "</span>"
        )
    html_step.append("</div>")
    st.markdown("\n".join(html_step), unsafe_allow_html=True)
    # Selo de Autenticidade Digital (efeito Typing)
    st.markdown(
        '<p class="typing-seal">🔐 PROTOCOLO DIGITAL ID 6224</p>',
        unsafe_allow_html=True,
    )
    # Carta Surpresa + Deck de Provas (só na página Instrutória)
    if aba == ABA_INSTRUTORIA:
        with st.expander("📎 Mesa de Provas (Deck & Eventos)", expanded=False):
            cargo = (perfil.get("cargo") or "Estagiário") if perfil else "Estagiário"
            evento = sortear_carta_surpresa(cargo)
            if evento:
                st.info(f"🃏 Carta Surpresa: {evento}")
            st.subheader("📎 Suas Provas (Mesa de Duelo)")
            if not cartas:
                st.write("Nenhuma carta de prova vinculada a este processo ainda.")
            else:
                # Estado local: quais cartas já foram juntadas aos autos neste processo
                key_usadas = f"cartas_usadas_{processo.get('id')}"
                usadas: List[int] = st.session_state.get(key_usadas, [])
                c1, c2, c3 = st.columns(3)
                cols = [c1, c2, c3]
                client_loc = client
                for i, carta in enumerate(cartas[:3]):
                    desc = carta.get("descricao", "Prova")
                    arm = bool(carta.get("armadilha", False))
                    icon = "📄" if i == 0 else "📑" if i == 1 else "📎"
                    is_usada = i in usadas
                    is_admin = _is_admin()
                    with cols[i]:
                        classes = "carta-neon fade-in"
                        if arm:
                            classes += " pulse-red"
                        selo = ""
                        if is_usada:
                            selo = (
                                "<span class='carta-selo-protocolo'>"
                                "ID de Protocolo "
                                f"{str(processo.get('id'))[:8].upper()}-{i+1}"
                                "</span>"
                            )
                        admin_badge = ""
                        if arm and is_admin:
                            admin_badge = (
                                "<span style='font-size:0.65rem; color:rgba(255,180,180,0.95);"
                                " text-transform:uppercase; letter-spacing:0.12em;'>"
                                "Fraude Potencial"
                                "</span>"
                            )
                        st.markdown(
                            f"""
<div class="{classes}">
  <div class="carta-neon-header">
    <div class="carta-neon-title">{icon} Carta {i+1}</div>
    {selo}
  </div>
  <div class="carta-neon-body">
    {desc}<br/>
    {admin_badge}
  </div>
</div>
""",
                            unsafe_allow_html=True,
                        )
                        # Botão de ação: só se não foi usada ainda
                        if not is_usada:
                            if st.button(
                                "Juntar aos Autos",
                                key=f"btn_juntar_carta_{processo.get('id')}_{i}",
                            ):
                                # Atualiza estado local para não reusar a carta neste processo
                                usadas_atual = set(usadas)
                                usadas_atual.add(i)
                                st.session_state[key_usadas] = list(usadas_atual)
                                # Atualiza Supabase: adiciona na lista de provas_apresentadas (se coluna existir)
                                try:
                                    data_proc = (
                                        client_loc.table("processos")
                                        .select("provas_apresentadas, status")
                                        .eq("id", processo["id"])
                                        .limit(1)
                                        .execute()
                                    )
                                    atual = (data_proc.data or [{}])[0]
                                    provas_apresentadas = atual.get("provas_apresentadas") or []
                                    if not isinstance(provas_apresentadas, list):
                                        provas_apresentadas = []
                                    provas_apresentadas.append(
                                        {
                                            "indice": i,
                                            "descricao": desc,
                                            "armadilha": arm,
                                            "momento": _agora_cuiaba().isoformat(),
                                        }
                                    )
                                    client_loc.table("processos").update(
                                        {"provas_apresentadas": provas_apresentadas}
                                    ).eq("id", processo["id"]).execute()
                                except Exception:
                                    # coluna opcional; se não existir, apenas ignora
                                    pass
                                # Integração com Juiz IA: comentário na timeline
                                try:
                                    status_atual_proc = (processo.get("status") or "ABERTO")
                                    pje_engine.registrar_movimentacao(
                                        str(processo["id"]),
                                        "Recebo a prova documental. Analisando veracidade...",
                                        f"Juiz IA (ID {get_id_jogador_atual()})",
                                        status_atual=status_atual_proc,
                                    )
                                except Exception:
                                    pass
                                # Alerta especial para carta armadilha
                                if arm:
                                    try:
                                        st.toast(
                                            "Prova registrada. Logs de integridade atualizados (monitorando possível armadilha).",
                                            icon="🧪",
                                        )
                                    except Exception:
                                        pass
                                    # Log silencioso em auditoria_fraudes (se a tabela existir)
                                    try:
                                        client_loc.table("auditoria_fraudes").insert(
                                            {
                                                "processo_id": str(processo["id"]),
                                                "id_jogador": get_id_jogador_atual(),
                                                "indice_carta": i,
                                                "descricao": desc,
                                                "criado_em": _agora_cuiaba().isoformat(),
                                            }
                                        ).execute()
                                    except Exception:
                                        pass
                                    # Marca carta armadilha em sessão para minigame de perícia
                                    st.session_state["pericia_digital_ativa"] = {
                                        "processo_id": str(processo["id"]),
                                        "indice_carta": i,
                                        "descricao": desc,
                                    }
                                st.success("Carta juntada aos autos com sucesso.")

    # Minigame de Perícia Digital (gatilho visual quando há carta armadilha recém-baixada)
    pericia_ctx = st.session_state.get("pericia_digital_ativa")
    if pericia_ctx and str(pericia_ctx.get("processo_id")) == str(processo.get("id")):
        with st.expander("🧪 Minigame de Perícia Digital", expanded=True):
            st.caption(
                "A prova selecionada está sob suspeita. Escolha uma técnica de perícia digital para fundamentar a arguição ou defesa."
            )
            st.markdown(
                f"**Prova em análise:** {pericia_ctx.get('descricao', '')}",
            )
            col_p1, col_p2, col_p3 = st.columns(3)
            escolha = None
            with col_p1:
                if st.button("Verificar metadados", key=f"btn_pericia_meta_{processo.get('id')}"):
                    escolha = "metadados"
            with col_p2:
                if st.button("Checar hash/assinatura", key=f"btn_pericia_hash_{processo.get('id')}"):
                    escolha = "hash"
            with col_p3:
                if st.button("Comparar versões/prints", key=f"btn_pericia_comp_{processo.get('id')}"):
                    escolha = "comparar"
            if escolha:
                if escolha == "metadados":
                    st.info("Perícia: metadados conferem com o horário e autor presumidos. Risco moderado de manipulação.")
                elif escolha == "hash":
                    st.success("Perícia: hash bate com o protocolo original. Forte indicativo de autenticidade do arquivo.")
                else:
                    st.warning("Perícia: divergências leves entre versões sugerem possível edição. Recomendado ouvir o perito.")
                # Após uma ação, podemos limpar o contexto para não reaparecer sempre
                st.session_state.pop("pericia_digital_ativa", None)

    # Página Documentos/Provas: upload LGPD + termo de audiência
    if aba == ABA_DOCS:
        st.markdown("---")
        st.subheader("📎 Upload de Documentos (Protocolo LGPD)")
        st.caption("DSI Standard: anonimização de CPFs/nomes/endereços (Cuiabá) e destruição imediata da RAM (gc.collect).")
        upload = st.file_uploader("Arquivo (texto)", type=["txt", "pdf"], key="lgpd_upload")
        if upload is not None:
            raw_bytes = upload.read()
            try:
                anon_bytes, tamanho = processar_upload_lgpd(
                    raw_bytes,
                    upload.name,
                    str(processo.get("id", "")),
                    ID_JOGADOR,
                )
                st.success(f"Documento anonimizado. Tamanho: {tamanho} bytes.")
                try:
                    st.text_area("Pré-visualização (anonimizado)", value=anon_bytes.decode("utf-8", errors="replace")[:5000], height=200, disabled=True)
                except Exception:
                    st.caption("Conteúdo binário ou não exibível.")
            except Exception as e:
                st.error(f"Erro no processamento LGPD: {e}")
            finally:
                del raw_bytes
                gc.collect()
        st.markdown("---")
        st.subheader("📜 Homologar Termo de Audiência de Conciliação")
        st.caption("Geração de valor entre partes, bônus 800 moedas (Art. 334 CPC), Selo Mestre no 5º acordo, XP dobrado na 1ª audiência.")
        valor_acordo_termo = st.number_input("Valor do acordo (moedas)", min_value=0.0, value=500.0, step=50.0, key="valor_acordo_termo")
        primeira_audiencia = st.checkbox("Acordo na primeira audiência (dobra XP)", value=True, key="primeira_audiencia")
        if st.button("Assinar Termo e Homologar Acordo", key="btn_assinar_termo"):
            id_autor = processo.get("id_autor") or ID_JOGADOR
            id_reu = processo.get("id_reu")
            if id_reu is None:
                id_reu = -1
            try:
                res = processar_termo_audiencia(
                    str(processo["id"]),
                    int(id_autor),
                    int(id_reu),
                    float(valor_acordo_termo),
                    ID_JOGADOR,
                    primeira_audiencia,
                    client,
                )
                st.success(
                    f"Termo homologado. Transferido {res['valor_transferido']} moedas. "
                    f"+{res['honorarios_conciliador']} honorários (Art. 334). "
                    f"Acordos consecutivos: {res['acordos_consecutivos']}."
                )
                if res.get("is_master_conciliador"):
                    st.balloons()
                    st.markdown('<p class="selo-mestre">🏅 Selo Mestre da Conciliação desbloqueado!</p>', unsafe_allow_html=True)
                st.rerun()
            except Exception as e:
                st.error(f"Erro ao homologar termo: {e}")

    # Páginas por fase: cada fase mostra só seu conteúdo
    if aba != ABA_DOCS:
        st.markdown("---")
        st.subheader("Conteúdo da fase")

    # Página Postulatória
    if aba == ABA_POSTULATORIA:
        st.markdown("### Fase Postulatória")
        # Botão de protocolo no topo da seção (visível sem scroll)
        proc_id_str = str(processo["id"])
        st.info("📋 **Protocole a petição inicial** para citar o réu.")
        clicou_protocolar = st.button("Protocolar Inicial", key="btn_protocolar_inicial", type="primary")
        if clicou_protocolar:
            try:
                with st.spinner("Assinando digitalmente e protocolando..."):
                    intimar_reu_apos_peticao(
                        processo_id=proc_id_str,
                        id_autor=get_id_jogador_atual(),
                        inicio_iso=_agora_cuiaba().isoformat(),
                        fim_iso=_agora_cuiaba().isoformat(),
                    )
                st.success("✅ Inicial protocolada. Réu será citado para contestar.")
                st.toast("Protocolo concluído com assinatura digital.", icon="🔐")
                st.rerun()
            except Exception as e:
                st.error(f"Erro ao protocolar: {e!r}")
        st.markdown("---")
        if rito_val == RITO_JEC:
            with st.expander("🗣️ Atermação (Lei 9.099/95) — relato simples → petição técnica", expanded=True):
                st.caption("No JEC (até 20 SM), você pode peticionar sem advogado. Descreva o fato em linguagem simples e o sistema reduz a escrito.")
                relato = st.text_area(
                    "Relato simples (linguagem comum)",
                    value=st.session_state.get("jec_aterma_relato", "") or (processo.get("descricao_fato") or ""),
                    height=140,
                    key="jec_aterma_relato",
                )
                c_a1, c_a2 = st.columns([1, 2])
                with c_a1:
                    if st.button("Gerar Inicial Técnica (Atermação)", key="btn_jec_atermar"):
                        texto_gerado = atermar_relato_para_inicial_jec(
                            relato,
                            valor_causa=float(processo.get("valor_causa", 0) or 0),
                            autor_id=int(processo.get("id_autor") or ID_JOGADOR),
                            reu_id=int(processo.get("id_reu") or -1),
                        )
                        st.session_state["sugestao_peticao"] = texto_gerado
                        try:
                            client.table("processos").update({"aterma_relato": relato}).eq("id", processo["id"]).execute()
                        except Exception:
                            pass
                        st.toast("📝 Atermação concluída. Inicial técnica gerada.", icon="✅")
                        st.rerun()
                with c_a2:
                    st.caption("Dica: depois, use o dropdown de fundamentação para reforçar artigos e ativar bônus.")
        if rito_val == RITO_JECRIM:
            with st.expander("🤝 Composição Civil (Art. 74 Lei 9.099/95) – JECRIM", expanded=False):
                st.caption("Antes da denúncia, vítima e autor do fato podem compor civilmente o dano. Se houver acordo, o processo é extinto.")
                valor_comp = st.number_input(
                    "Valor do acordo (moedas)",
                    min_value=0.0,
                    value=300.0,
                    step=50.0,
                    key="jec_comp_valor",
                )
                id_autor_proc = int(processo.get("id_autor") or get_id_jogador_atual())
                id_reu_proc = int(processo.get("id_reu") or -1)
                col_cc1, col_cc2 = st.columns([1, 2])
                with col_cc1:
                    if st.button("Homologar Composição Civil (Art. 74)", key="btn_jecrim_comp"):
                        try:
                            res = homologar_composicao_civil_jecrim(
                                str(processo["id"]),
                                id_autor_proc,
                                id_reu_proc,
                                float(valor_comp),
                                client,
                            )
                            st.success(
                                f"Composição Civil homologada. Transferido {res['valor_transferido']:.0f} moedas do Réu para o Autor. Processo extinto."
                            )
                            st.rerun()
                        except Exception as e:
                            st.error(f"Erro ao homologar composição civil: {e}")
                with col_cc2:
                    texto_comp = template_composicao_civil(float(valor_comp))
                    st.caption(texto_comp)
        # Dropdown de "Fundamentação Legal" (artigos) que insere texto padrão no INÍCIO da petição
        opcoes_artigos = ["(Selecione um artigo)"]
        sug_acao = sugerir_fundamento_por_acao(rito_val, "Protocolar Inicial")
        if rito_val in (RITO_CIVEL, RITO_JEC):
            opcoes_artigos += ["Art. 319 (CPC/2015)", "Art. 334 (CPC/2015)", "Art. 335 (CPC/2015)"]
        else:
            opcoes_artigos += ["Art. 41 (CPP)", "Art. 396-A (CPP)", "Art. 400 (CPP)", "Art. 381 (CPP)"]
        sel_art = st.selectbox("Fundamentação Legal (Artigos)", opcoes_artigos, key="fund_artigos_select")
        if sel_art and sel_art != "(Selecione um artigo)":
            # Gera bloco padrão para inserir
            if "319" in sel_art:
                bloco = sugerir_fundamento(rito_val, "Petição Inicial")
                artigo_raw = "Art. 319 CPC"
            elif "334" in sel_art:
                bloco = sugerir_fundamento(rito_val, "Audiência de Conciliação")
                artigo_raw = "Art. 334 CPC"
            elif "335" in sel_art:
                bloco = sugerir_fundamento(rito_val, "Contestação")
                artigo_raw = "Art. 335 CPC"
            elif "396" in sel_art:
                bloco = sugerir_fundamento(rito_val, "Resposta à Acusação")
                artigo_raw = "Art. 396-A CPP"
            elif "41" in sel_art:
                bloco = sugerir_fundamento(rito_val, "Denúncia")
                artigo_raw = "Art. 41 CPP"
            elif "400" in sel_art:
                bloco = sugerir_fundamento(rito_val, "Audiência de Instrução")
                artigo_raw = "Art. 400 CPP"
            elif "381" in sel_art:
                bloco = sugerir_fundamento(rito_val, "Sentença")
                artigo_raw = "Art. 381 CPP"
            else:
                bloco, artigo_raw = "", sel_art
            if bloco:
                # Garante que bloco seja texto simples (evita erros se vier tupla/objeto)
                bloco_txt = bloco[0] if isinstance(bloco, tuple) else str(bloco)
                atual = st.session_state.get("sugestao_peticao", "") or ""
                if not atual.strip().startswith(bloco_txt.strip()[:30]):
                    st.session_state["sugestao_peticao"] = (bloco_txt.strip() + "\n\n" + atual.strip()).strip() + "\n"
                try:
                    marcar_fundamento_usado(str(processo["id"]), ID_JOGADOR, artigo_raw, client=client)
                except Exception:
                    pass
                st.rerun()
        # Selectbox Fundamentação Legal: ao selecionar, preenche o Editor com o template
        opcoes_fund = ["(Selecione um modelo)"] + list(TEMPLATES_FUNDAMENTACAO_LEGAL.keys())
        if "sugestao_peticao" not in st.session_state:
            st.session_state["sugestao_peticao"] = ""
        if "fundamentacao_selecionada" not in st.session_state:
            st.session_state["fundamentacao_selecionada"] = "(Selecione um modelo)"
        idx_sel = opcoes_fund.index(st.session_state["fundamentacao_selecionada"]) if st.session_state["fundamentacao_selecionada"] in opcoes_fund else 0
        sel_fund = st.selectbox(
            "Fundamentação Legal",
            opcoes_fund,
            index=idx_sel,
            key="select_fundamentacao",
        )
        if sel_fund and sel_fund != "(Selecione um modelo)":
            if sel_fund != st.session_state.get("fundamentacao_selecionada"):
                st.session_state["sugestao_peticao"] = get_template_fundamentacao(sel_fund)
                st.session_state["fundamentacao_selecionada"] = sel_fund
                st.rerun()
        # Botão alternativo: sugerir por rito/fase
        fase_legal = "Petição Inicial" if is_civel else "Denúncia"
        if rito == "JECRIM":
            fase_legal = "Representação/Denúncia"
        if st.button("📜 Sugerir fundamento (BIBLIOTECA_LEGAL)"):
            st.session_state["sugestao_peticao"] = sugerir_fundamento(rito_val, fase_legal)
            if rito == "JECRIM" and "Transação Penal" in fase_legal:
                st.info("JECRIM: Transação Penal deve citar obrigatoriamente o Art. 76 da Lei 9.099/95.")
            st.rerun()
        # Editor com Papel Timbrado Digital (fundo diferenciado)
        st.markdown("<div class='editor-timbrado'>", unsafe_allow_html=True)
        texto = st.text_area(
            "Editor de Petições (Anti-IA) - Papel Timbrado Digital",
            value=st.session_state.get("sugestao_peticao", ""),
            key="peticao_inicial",
        )
        st.markdown("</div>", unsafe_allow_html=True)
        # Selo de Autenticidade Digital (Hash) com typing effect assim que há texto
        if texto.strip():
            hash_selo = gerar_hash_selo_autenticidade(texto, ID_JOGADOR)
            st.markdown(
                f'<p class="typing-seal">🔐 Selo: {hash_selo}</p>',
                unsafe_allow_html=True,
            )
        # Manter sugestão sincronizada com o que está no editor
        if texto and texto != st.session_state.get("sugestao_peticao"):
            st.session_state["sugestao_peticao"] = texto
        # Bloqueio de paste via JS
        st.markdown(
            """
<script>
document.addEventListener("DOMContentLoaded", function() {
  const iframeDoc = window.parent.document;
  const tas = iframeDoc.querySelectorAll('textarea[data-testid="stTextArea"]');
  tas.forEach(function(ta) {
    ta.addEventListener("paste", function(e) {
      e.preventDefault();
      alert("MODO AUTENTICIDADE ATIVO: colar está desativado. Digite manualmente.");
    });
  });
});
</script>
""",
            unsafe_allow_html=True,
        )
        # Confirmar seleção: ativa bônus de 10% de recompensa
        proc_id_str = str(processo["id"])
        bonus_key = f"bonus_celeridade_ja_{proc_id_str}"
        if st.button("✅ Confirmar seleção (ativar bônus 10%)", key="btn_confirmar_bonus"):
            if st.session_state.get(bonus_key):
                st.info("Bônus de 10% já foi ativado para este processo.")
            else:
                pinicio = processo.get("prazo_dono_vez_inicio") or _agora_cuiaba()
                inicio_iso = pinicio.isoformat() if hasattr(pinicio, "isoformat") else str(pinicio)
                try:
                    bonus = confirmar_selecao_fundamento(proc_id_str, ID_JOGADOR, inicio_iso)
                    if bonus is not None:
                        st.session_state[bonus_key] = True
                        st.success(f"Bônus de 10% ativado! +{bonus:.2f} moedas de celeridade.")
                    else:
                        st.warning("Bônus não aplicado (prazo ou valor da causa).")
                except Exception as e:
                    st.error(f"Erro ao ativar bônus: {e}")
        st.caption("Preencha o editor acima (opcional); o botão **Protocolar Inicial** está no topo desta seção.")

    # Página Instrutória
    elif aba == ABA_INSTRUTORIA:
        st.markdown("### Fase Instrutória - Central de Provas")
        # Botão para réu protocolar contestação e avançar para a fase decisória
        id_reu_proc = processo.get("id_reu")
        if id_reu_proc is None:
            id_reu_proc = get_id_jogador_atual()
        st.info("📋 **Prazo para o réu** — Protocole a contestação para concluso à sentença.")
        clicou_contestacao = st.button("Protocolar Contestação", key="btn_protocolar_contestacao", type="primary")
        if clicou_contestacao:
            try:
                with st.spinner("Protocolando contestação..."):
                    protocolar_contestacao(
                        str(processo["id"]),
                        int(id_reu_proc),
                        responsavel=f"Réu (ID {get_id_jogador_atual()})",
                        client=client,
                    )
                st.success("✅ Contestação protocolada. Processo concluso para sentença.")
                st.toast("Avançando para a Fase Decisória.", icon="⚖️")
                st.rerun()
            except Exception as e:
                st.error(f"Erro ao protocolar contestação: {e!r}")
        st.markdown("---")
        st.subheader("Documentos Disponíveis")
        if not cartas:
            st.write("Ainda não há cartas de prova disponíveis.")
        else:
            # Lista de escolhas com índice associado
            opcoes = [
                f"Carta {i+1}: {c.get('descricao', 'Prova')}" for i, c in enumerate(cartas[:3])
            ]
            escolha = st.radio(
                "Escolha qual carta anexar agora ao processo:",
                opcoes,
            )
            st.info(
                "Se anexar uma Carta Armadilha (⚠️), o risco de perder na sentença aumenta."
            )
            if st.button("Anexar Carta de Prova Selecionada"):
                idx = opcoes.index(escolha)
                carta = cartas[idx]
                desc = carta.get("descricao", "Prova")
                arm = bool(carta.get("armadilha"))

                client = get_supabase_client()
                # Hash MD5 do anexo (selo digital)
                base = f"{processo['id']}|{idx}|{desc}|{datetime.utcnow().isoformat()}"
                hash_md5 = hashlib.md5(base.encode("utf-8")).hexdigest()

                # Registro na timeline (andamentos)
                try:
                    client.table("andamentos").insert(
                        {
                            "processo_id": processo["id"],
                            "data_hora": _agora_cuiaba().isoformat(),
                            "movimentacao": f"JUNTADA DE DOCUMENTO - PROVA: {desc}",
                            "responsavel": f"Advogado (ID {ID_JOGADOR})",
                            "hash_md5": hash_md5,
                        }
                    ).execute()
                except Exception:
                    # se coluna hash_md5 não existir, insere sem ela
                    client.table("andamentos").insert(
                        {
                            "processo_id": processo["id"],
                            "data_hora": _agora_cuiaba().isoformat(),
                            "movimentacao": f"JUNTADA DE DOCUMENTO - PROVA: {desc} | MD5={hash_md5}",
                            "responsavel": f"Advogado (ID {ID_JOGADOR})",
                        }
                    ).execute()

                # Flag interna de possível fraude se anexar Carta Armadilha
                if arm:
                    try:
                        client.table("processos").update(
                            {"possui_fraude": True}
                        ).eq("id", processo["id"]).execute()
                    except Exception:
                        pass

                st.success(
                    f"Documento anexado: {desc}. Selo Digital (MD5): `{hash_md5[:12]}...`"
                )

    # Página Decisória
    elif aba == ABA_DECISORIA:
        st.markdown("### Fase Decisória - Sentença")
        st.info("⚖️ **Processo concluso para sentença.** Escolha PROCEDENTE ou IMPROCEDENTE, use o template (opcional) e clique em **Proferir Sentença** para encerrar a 1ª instância.")
        client = get_supabase_client()
        # Mostrar anexos registrados em andamentos com hash
        st.subheader("Documentos Anexados")
        try:
            movs = (
                client.table("andamentos")
                .select("*")
                .eq("processo_id", processo["id"])
                .order("data_hora")
                .execute()
            ).data or []
        except Exception:
            movs = []
        anexos = [
            m for m in movs if "JUNTADA DE DOCUMENTO" in (m.get("movimentacao") or "")
        ]
        if anexos:
            labels = [
                f"{_fmt_dt(m.get('data_hora'))} - {m.get('movimentacao')}"
                for m in anexos
            ]
            escolhido = st.selectbox(
                "Clique em um anexo para ler o conteúdo da carta:", labels
            )
            m_sel = anexos[labels.index(escolhido)]
            st.info(m_sel.get("movimentacao"))
            h = m_sel.get("hash_md5")
            if h:
                st.caption(f"Selo Digital (MD5): `{h}`")
        else:
            st.write("Nenhum documento anexado registrado na timeline.")

        # Sentença de Mérito (Template Automático): inserir no Editor quando fase decisória
        if "texto_sentenca" not in st.session_state:
            st.session_state["texto_sentenca"] = ""
        col_sent, _ = st.columns([2, 1])
        with col_sent:
            procedente = st.radio("Julgamento", ["PROCEDENTE", "IMPROCEDENTE"], horizontal=True, key="sentenca_procedente")
            artigo_sel = st.text_input("Artigo na fundamentação", value="487, I, CPC", key="sentenca_artigo")
        if st.button("Inserir template Sentença de Mérito"):
            template = get_template_sentenca_merito(
                processo,
                artigo=artigo_sel or "487, I, CPC",
                procedente=(procedente == "PROCEDENTE"),
            )
            st.session_state["texto_sentenca"] = template
            st.session_state["sentenca_texto"] = template  # mesmo key do text_area para o valor aparecer
            st.rerun()
        st.markdown("<div class='editor-timbrado'>", unsafe_allow_html=True)
        texto_sentenca = st.text_area(
            "Campo de Sentença (Magistrado) - Papel Timbrado Digital",
            value=st.session_state.get("texto_sentenca", ""),
            key="sentenca_texto",
            height=320,
        )
        st.markdown("</div>", unsafe_allow_html=True)
        st.session_state["texto_sentenca"] = texto_sentenca or ""
        if texto_sentenca.strip():
            hash_sentenca = gerar_hash_selo_autenticidade(texto_sentenca, ID_JOGADOR)
            st.markdown(
                f'<p class="typing-seal">Assinatura Digital (Hash): {hash_sentenca}</p>',
                unsafe_allow_html=True,
            )
        # Single-player: sempre permite proferir sentença para você continuar jogando
        dono_vez = processo.get("dono_da_vez")
        is_minha_vez = dono_vez is None or dono_vez == "" or int(dono_vez) == get_id_jogador_atual()
        classe_btn = "btn-pulse" if is_minha_vez else ""
        st.markdown(f"<div class='{classe_btn}'>", unsafe_allow_html=True)
        clicou_sentenciar = st.button(
            "Proferir Sentença",
            key="btn_proferir_sentenca",
            type="primary",
        )
        st.markdown("</div>", unsafe_allow_html=True)
        if clicou_sentenciar:
            id_autor = processo.get("id_autor") or ID_JOGADOR
            id_reu = processo.get("id_reu")
            if id_reu is None:
                id_reu = -1
            id_vencedor = int(id_autor) if procedente == "PROCEDENTE" else int(id_reu)
            rito_proc = (processo.get("rito") or processo.get("competencia") or "CIVEL").upper()
            try:
                with st.spinner("Assinando digitalmente e sentenciando..."):
                    id_juiz_atual = get_id_jogador_atual()
                    res = protocolar_sentenca_final(
                        str(processo["id"]),
                        id_vencedor,
                        rito_proc,
                        responsavel=f"Magistrado (ID {id_juiz_atual})",
                        client=client,
                    )
                st.success(
                    f"Sentença protocolada. Honorários de **{res['honorarios']:.0f}** moedas creditados ao vencedor. "
                    "Ações concluídas +1 ao emitir Certidão de Trânsito (72h sem recurso) ou ao homologar Termo de Acordo."
                )
                st.toast("✅ Sentença assinada e publicada no sistema.", icon="⚖️")
                if id_vencedor == ID_JOGADOR:
                    st.balloons()
                    st.markdown(
                        '<p class="selo-vitoria">⚖️ Vitória Judicial</p>',
                        unsafe_allow_html=True,
                    )
                st.rerun()
            except Exception as e:
                st.error(f"Erro ao protocolar sentença: {e}")

    # Página Recursal
    elif aba == ABA_RECURSAL:
        st.markdown("### Fase Recursal - Recurso Inominado (Art. 42 Lei 9.099/95)")
        dentro_prazo, data_limite = verificar_prazo_recurso(processo)
        recurso_interposto = bool(processo.get("recurso_interposto"))
        id_vencedor_sent = processo.get("id_vencedor_sentenca")
        is_vencido = (
            id_vencedor_sent is not None
            and int(id_vencedor_sent) != ID_JOGADOR
            and (ID_JOGADOR == processo.get("id_autor") or ID_JOGADOR == processo.get("id_reu"))
        )
        if recurso_interposto:
            st.info("Recurso interposto. Efeito suspensivo: pagamento congelado até julgamento da Turma.")
            col_m, col_r = st.columns(2)
            with col_m:
                if st.button("Turma: Mantida (recurso não provido)"):
                    try:
                        res = julgar_recurso_turma(str(processo["id"]), manter_sentenca=True, client=client)
                        st.success("Acórdão: Sentença MANTIDA.")
                        st.rerun()
                    except Exception as e:
                        st.error(str(e))
            with col_r:
                if st.button("Turma: Reformada (recurso provido)"):
                    try:
                        res = julgar_recurso_turma(str(processo["id"]), manter_sentenca=False, client=client)
                        st.success(f"Acórdão: Sentença REFORMADA. Honorários devolvidos ao recorrente.")
                        st.rerun()
                    except Exception as e:
                        st.error(str(e))
        elif is_vencido and dentro_prazo:
            st.caption(f"Prazo de 10 dias para recurso. Limite: {data_limite.strftime('%d/%m/%Y %H:%M')} (Cuiabá). Preparo: {PREPARO_RECURSAL:.0f} moedas.")
            if "texto_recurso" not in st.session_state:
                st.session_state["texto_recurso"] = ""
            if st.button("Inserir template Recurso Inominado"):
                st.session_state["texto_recurso"] = get_template_recurso_inominado(processo)
                st.rerun()
            st.markdown("<div class='editor-timbrado'>", unsafe_allow_html=True)
            texto_rec = st.text_area(
                "Razões do Recurso Inominado (Art. 42 Lei 9.099/95)",
                value=st.session_state.get("texto_recurso", ""),
                key="recurso_inominado_editor",
                height=280,
            )
            st.markdown("</div>", unsafe_allow_html=True)
            if texto_rec.strip():
                hash_rec = gerar_hash_selo_autenticidade(texto_rec, ID_JOGADOR)
                st.markdown(f'<p class="typing-seal">Assinatura Digital (Hash): {hash_rec}</p>', unsafe_allow_html=True)
            if st.button("Interpor Recurso (descontar preparo 500 moedas)"):
                try:
                    res = protocolar_recurso_inominado(str(processo["id"]), ID_JOGADOR, client=client)
                    if res.get("recurso_deserto"):
                        st.error(f"Recurso DESERTO: {res.get('motivo', 'saldo insuficiente')}.")
                    else:
                        st.success(f"Recurso interposto. Preparo {res.get('preparo_pago')} moedas. +{res.get('xp_ganho')} XP. Efeito suspensivo ativo.")
                        st.rerun()
                except Exception as e:
                    st.error(str(e))
        elif not dentro_prazo and not recurso_interposto and processo.get("sentenca_em"):
            if processo.get("certidao_transito_emitida"):
                cert_texto = get_template_certidao_transito(processo)
                st.success("Certidão de Trânsito em Julgado já emitida.")
                st.text_area("Texto da Certidão", value=cert_texto, height=200, disabled=True)
            else:
                if st.button("Emitir Certidão de Trânsito em Julgado"):
                    try:
                        res = emitir_certidao_transito(str(processo["id"]), client=client)
                        if res.get("ja_emitida"):
                            st.info("Certidão já estava emitida.")
                        else:
                            st.success("Certidão emitida. Processo pronto para Cumprimento de Sentença ou Arquivamento.")
                            st.rerun()
                    except Exception as e:
                        st.error(str(e))
                st.caption("Prazo recursal encerrado sem manifestação. Emita a certidão para concluir.")

    # JECRIM – Audiência Preliminar (Composição, Transação, Suspensão)
    if rito_val == RITO_JECRIM and aba in (ABA_INSTRUTORIA, ABA_POSTULATORIA):
        st.markdown("---")
        st.subheader("⚖️ JECRIM – Audiência Preliminar (Lei 9.099/95)")
        st.caption("Fase de Ouro: antes da denúncia, o sistema apresenta três caminhos consensuais.")

        with st.expander("📜 Transação Penal (Art. 76)", expanded=False):
            st.caption("Se não houve composição civil, o Ministério Público (IA) oferece proposta para evitar a denúncia.")
            modo = st.radio(
                "Proposta da IA",
                ["Pagar moedas", "Prestar serviços (perda de XP)"],
                key="jecrim_tp_modo",
            )
            valor_tp = st.number_input(
                "Valor em moedas (cestas básicas)",
                min_value=0.0,
                value=400.0,
                step=50.0,
                key="jecrim_tp_valor",
            )
            perda_xp = st.number_input(
                "Perda temporária de XP (serviços)",
                min_value=0,
                value=150,
                step=50,
                key="jecrim_tp_xp",
            )
            id_acusado = int(processo.get("id_reu") or get_id_jogador_atual())
            beneficio_disponivel = pode_usar_beneficio_9099(id_acusado, client)
            texto_mp = template_transacao_penal(float(valor_tp))
            st.markdown(
                f"""
<div class="fade-in card-mp-dourado">
  <div class="proc-card-title">📜 Proposta do Ministério Público (Art. 76 Lei 9.099/95)</div>
  <div class="proc-card-meta">
    {texto_mp.replace('\n', '<br/>')}
  </div>
</div>
""",
                unsafe_allow_html=True,
            )
            if not beneficio_disponivel:
                info_reu = pje_engine.consultar_antecedentes(id_acusado, client)
                reinc = info_reu.get("reu_reincidente")
                usados = info_reu.get("ultimos_beneficios_9099", 0)
                if reinc:
                    st.error(
                        "🚨 **Benefício 9.099 bloqueado:** Réu reincidente. Transação Penal (Art. 76 Lei 9.099/95) "
                        "não pode ser concedida. Distribuição bloqueada conforme normas do TJMT.",
                        icon="⚠️",
                    )
                else:
                    st.warning(
                        f"⚠️ **Benefício 9.099 bloqueado:** Regra de reincidência (1 transação penal a cada 5 processos). "
                        f"Benefícios 9.099 usados recentemente: {usados}. Ajuste conforme Lei 9.099/95.",
                        icon="⚠️",
                    )

            col_t1, col_t2 = st.columns(2)
            with col_t1:
                if st.button(
                    "✅ ACEITAR ACORDO",
                    key="btn_jecrim_tp_aceitar",
                    disabled=not beneficio_disponivel,
                ):
                    try:
                        if modo.startswith("Pagar"):
                            aplicar_transacao_penal_jecrim(
                                str(processo["id"]),
                                id_acusado=id_acusado,
                                modo="moedas",
                                valor_moedas=float(valor_tp),
                                perda_xp=int(perda_xp),
                                client=client,
                            )
                            st.success("Transação Penal homologada com pagamento em moedas. Processo extinto.")
                        else:
                            aplicar_transacao_penal_jecrim(
                                str(processo["id"]),
                                id_acusado=id_acusado,
                                modo="servicos",
                                valor_moedas=float(valor_tp),
                                perda_xp=int(perda_xp),
                                client=client,
                            )
                            st.success("Transação Penal homologada com prestação de serviços (perda de XP). Processo extinto.")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Erro na Transação Penal: {e}")
            with col_t2:
                if st.button("❌ RECUSAR – SEGUIR PARA PROCESSO", key="btn_jecrim_tp_recusar"):
                    st.info("Transação Penal recusada. O processo seguirá para a fase de denúncia e instrução.")

        with st.expander("⏸️ Suspensão Condicional do Processo (Art. 89)", expanded=False):
            st.caption("Para crimes com pena mínima igual ou superior a 1 ano, é possível propor suspensão condicional (período de prova).")
            texto_sursis = template_suspensao_condicional(anos=2)
            st.markdown(
                f"<div class='card-civel fade-in'><div class='proc-card-meta'>{texto_sursis.replace(chr(10), '<br/>')}</div></div>",
                unsafe_allow_html=True,
            )
            st.info("No protótipo, a suspensão apenas apresenta as condições; a lógica de 2 rodadas pode ser evoluída em uma próxima versão.")

    # Página Executiva
    elif aba == ABA_EXECUTIVA:
        st.markdown("### Fase Executiva")
        st.info("💸 **Transfira a condenação (valor da causa) ao vencedor.** Clique abaixo para creditar as moedas.")
        if st.button("Cumprimento de Sentença", key="btn_cumprimento_sentenca", type="primary"):
            try:
                with st.spinner("Executando cumprimento..."):
                    res = cumprimento_sentenca(str(processo["id"]), client=client)
                if res.get("ja_realizado"):
                    st.info("Cumprimento de Sentença já foi realizado para este processo.")
                else:
                    valor = res.get("valor_transferido", 0)
                    id_vencedor = res.get("id_vencedor")
                    novo_saldo = res.get("novo_saldo_vencedor")
                    saldo_anterior = res.get("saldo_anterior_vencedor")
                    sou_vencedor = id_vencedor == get_id_jogador_atual()
                    # Destaque sempre visível: atualização de honorários (como no terminal)
                    if novo_saldo is not None and saldo_anterior is not None:
                        sinal = "+" if valor >= 0 else ""
                        st.markdown(
                            f"""
                            <div style="
                                background: linear-gradient(135deg, #0d5c2e 0%, #1a7d3d 100%);
                                color: white; padding: 1rem 1.5rem; border-radius: 12px;
                                font-size: 1.2rem; margin: 1rem 0; border: 2px solid #22c55e;
                                box-shadow: 0 4px 12px rgba(0,0,0,0.2);
                            ">
                                <strong>💸 Honorários atualizados (em destaque)</strong><br/>
                                <span style="font-size: 1.5rem; font-weight: bold;">
                                    {saldo_anterior:,.1f} → {novo_saldo:,.1f} moedas ({sinal}{valor:,.0f})
                                </span><br/>
                                <small>Vencedor ID {id_vencedor}. Confira o saldo na sidebar.</small>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    st.success(f"✅ **{valor:.0f} moedas** creditadas ao vencedor (ID {id_vencedor}).")
                    st.rerun()
            except Exception as e:
                st.error(f"Erro no cumprimento: {e!r}")



if __name__ == "__main__":
    main()

