"""
pje_completo.py

Dashboard completo do PJe-Game em Streamlit.

Telas:
- Cadastro/Login: escolha de ID e modo (Fila de Sorteio / Montar Equipe).
- Painel de Controle (Home): lista de processos e dono da vez.
- Visualizador de Processo (Capa / Movimentações / Documentos).
- Salas de Audiência (Conciliação, Instrução e Julgamento).
- Visão por Papel: botões mudam conforme autor / réu / juiz.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

import streamlit as st

from gerar_caso import ID_COLUNA_JOGADOR, get_supabase_client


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


def get_perfil(client, id_jogador: int) -> Optional[Dict[str, Any]]:
    resp = (
        client.table("perfis")
        .select("*")
        .eq(ID_COLUNA_JOGADOR, id_jogador)
        .limit(1)
        .execute()
    )
    return resp.data[0] if resp.data else None


def get_processos_do_usuario(client, id_jogador: int) -> List[Dict[str, Any]]:
    # Considera qualquer papel: autor, réu, juiz ou id_jogador
    resp = (
        client.table("processos")
        .select("*")
        .or_(
            f"id_jogador.eq.{id_jogador},id_autor.eq.{id_jogador},id_reu.eq.{id_jogador},id_juiz.eq.{id_jogador}"
        )
        .order("created_at", desc=True)
        .execute()
    )
    return resp.data or []


def get_andamentos(client, processo_id: str) -> List[Dict[str, Any]]:
    resp = (
        client.table("andamentos")
        .select("*")
        .eq("processo_id", processo_id)
        .order("data_hora")
        .execute()
    )
    return resp.data or []


def inferir_papel(proc: Dict[str, Any], id_jogador: int) -> str:
    if str(proc.get("id_autor")) == str(id_jogador):
        return "Advogado Autor"
    if str(proc.get("id_reu")) == str(id_jogador):
        return "Advogado Réu"
    if str(proc.get("id_juiz")) == str(id_jogador):
        return "Magistrado"
    return "Observador"


def tela_login() -> Optional[int]:
    st.title("PJe-Game - Login")
    st.write("Informe seu ID de jogador para entrar no Código de Honra RPG.")

    default_id = st.session_state.get("id_jogador", 6224)
    id_input = st.number_input(
        "ID do Jogador", min_value=1, step=1, value=int(default_id)
    )

    col1, col2 = st.columns(2)
    modo = None
    with col1:
        if st.button("Entrar na Fila de Sorteio"):
            modo = "fila"
    with col2:
        if st.button("Montar Equipe com Amigos"):
            modo = "equipe"

    if modo and id_input:
        st.session_state["id_jogador"] = int(id_input)
        st.session_state["login_modo"] = modo
        st.session_state["logged_in"] = True
        return int(id_input)

    return None


def tela_home(client, id_jogador: int) -> None:
    st.header("Painel de Controle")
    st.subheader("Meus Processos")
    processos = get_processos_do_usuario(client, id_jogador)
    if not processos:
        st.info("Você ainda não possui processos no sistema.")
        return

    linhas = []
    for p in processos:
        pid = p.get("id")
        numero = p.get("numero_processo") or pid
        status = p.get("status") or "-"
        dono = p.get("dono_da_vez")
        papel = inferir_papel(p, id_jogador)
        linhas.append(
            {
                "Número": str(numero),
                "Status": status,
                "Dono da vez": dono,
                "Meu Papel": papel,
                "UUID": pid,
            }
        )

    st.table(linhas)

    # Permite escolher um processo para detalhar
    opcoes = {l["Número"]: l["UUID"] for l in linhas if l["UUID"]}
    escolha = st.selectbox("Ver detalhes do processo:", [""] + list(opcoes.keys()))
    if escolha:
        st.session_state["processo_selecionado"] = opcoes[escolha]
        st.success(f"Processo selecionado: {escolha}. Vá para a aba 'Processo'.")


def tela_processo(client, id_jogador: int) -> None:
    st.header("Visualizador de Processo (PJe)")
    proc_id = st.session_state.get("processo_selecionado")
    if not proc_id:
        st.info("Nenhum processo selecionado. Volte ao Painel de Controle e escolha um.")
        return

    resp = client.table("processos").select("*").eq("id", proc_id).execute()
    if not resp.data:
        st.error("Processo não encontrado.")
        return
    proc = resp.data[0]

    # Atribuição automática de papel se campos estiverem None
    needs_update = False
    update_fields: Dict[str, Any] = {}
    if proc.get("id_autor") is None:
        update_fields["id_autor"] = id_jogador
        needs_update = True
    if proc.get("id_reu") is None:
        update_fields["id_reu"] = -1  # NPC réu por padrão
        needs_update = True
    if proc.get("id_juiz") is None:
        update_fields["id_juiz"] = -2  # NPC juiz por padrão
        needs_update = True
    if needs_update:
        client.table("processos").update(update_fields).eq("id", proc_id).execute()
        proc.update(update_fields)

    papel = inferir_papel(proc, id_jogador)
    tabs = st.tabs(["Capa", "Movimentações", "Documentos/Provas"])

    with tabs[0]:
        st.subheader("Capa do Processo")
        numero = proc.get("numero_processo") or proc.get("id")
        valor = proc.get("valor_causa") or "-"
        assunto = proc.get("caso_descricao") or proc.get("tema") or "Indenização em Cuiabá"
        st.markdown(f"**Número:** `{numero}`")
        st.markdown(f"**Assunto:** {assunto}")
        st.markdown(f"**Valor da causa:** `{valor}` moedas")
        st.markdown(
            f"**Partes:** Autor: `{proc.get('id_autor')}` | Réu: `{proc.get('id_reu')}` | Juiz: `{proc.get('id_juiz')}`"
        )
        st.markdown(f"**Status atual:** `{proc.get('status') or '-'}`")
        st.markdown(f"**Seu papel neste processo:** **{papel}**")
        # Resumo do caso / descrição do fato
        resumo = proc.get("descricao_fato")
        if not resumo:
            # Gera um texto base simples se ainda não houver descrição
            resumo = (
                "O cliente alega que comprou um produto e não recebeu a entrega completa, "
                "sofrendo prejuízos materiais e morais em razão da conduta da parte ré em Cuiabá."
            )
        st.markdown("**Resumo do Caso / Descrição do Fato:**")
        st.write(resumo)

    with tabs[1]:
        st.subheader("Movimentações")
        movs = get_andamentos(client, proc_id)
        if not movs:
            st.write("Sem movimentações registradas ainda.")
        else:
            for m in movs:
                dt = _fmt_dt(m.get("data_hora") or m.get("created_at"))
                evento = (m.get("movimentacao") or "").strip()
                resp = (m.get("responsavel") or "").strip()
                st.markdown(
                    f"**{dt}** - `[{evento.upper()}]`  \n"
                    f"*Responsável:* {resp}"
                )

    with tabs[2]:
        st.subheader("Documentos / Provas")
        cartas = proc.get("cartas_de_prova") or []
        if not cartas:
            st.write("Ainda não há cartas de prova anexadas a este processo.")
        else:
            c1, c2, c3 = st.columns(3)
            cols = [c1, c2, c3]
            for i, carta in enumerate(cartas[:3]):
                desc = carta.get("descricao", "Prova")
                arm = carta.get("armadilha", False)
                with cols[i]:
                    st.markdown(
                        f"**Carta {i+1}**  \n"
                        f"{desc}  \n"
                        f"{'⚠️ Carta Armadilha' if arm else ''}"
                    )
                    if st.button(f"Anexar ao Processo (Carta {i+1})", key=f"anexar_{proc_id}_{i}"):
                        client.table("andamentos").insert(
                            {
                                "processo_id": proc_id,
                                "data_hora": datetime.utcnow().isoformat(),
                                "movimentacao": f"JUNTADA DE DOCUMENTO - PROVA: {desc}",
                                "responsavel": f"Advogado (ID {id_jogador})",
                            }
                        ).execute()
                        st.success(f"Documento anexado: {desc}")

    st.markdown("---")
    st.subheader("Ações Disponíveis (Visão por Papel)")
    cartas = proc.get("cartas_de_prova") or []
    if papel.startswith("Advogado Autor"):
        st.markdown("**Editor de Petições (Anti-IA)**")
        if not cartas:
            st.info("Aguardando geração das Cartas de Prova para este processo.")
            return
        texto = st.text_area(
            "Digite manualmente sua Petição Inicial com base no resumo e nas provas.",
            key=f"peticao_inicial_{proc_id}",
        )
        pode_protocolar = bool(texto.strip())
        if st.button("Protocolar Petição Inicial", disabled=not pode_protocolar):
            st.info(
                "Aqui você integraria com o editor Anti-IA / pje_engine.intimar_reu_apos_peticao."
            )
    elif papel == "Advogado Réu":
        if st.button("Contestar"):
            st.info("Aqui você implementaria a contestação e eventual Incidente de Falsidade.")
    elif papel == "Magistrado":
        if st.button("Proferir Sentença"):
            st.info("Aqui você chamaria pje_engine.sentenciar_procedente.")
    else:
        st.write("Sem ações específicas para observadores neste momento.")


def tela_audiencia(client, id_jogador: int) -> None:
    st.header("Salas de Audiência")
    proc_id = st.session_state.get("processo_selecionado")
    if not proc_id:
        st.info("Nenhum processo selecionado. Volte ao Painel de Controle e escolha um.")
        return

    resp = client.table("processos").select("*").eq("id", proc_id).execute()
    if not resp.data:
        st.error("Processo não encontrado.")
        return
    proc = resp.data[0]

    papel = inferir_papel(proc, id_jogador)

    tabs = st.tabs(["Conciliação", "Instrução e Julgamento"])

    # Simples chats locais por enquanto (sem integração com backend de audiência)
    with tabs[0]:
        st.subheader("Sala de Conciliação")
        st.write("Chat focado em acordo. Se houver acordo, o processo pode ser encerrado com divisão de honorários.")
        if "chat_conc" not in st.session_state:
            st.session_state["chat_conc"] = []
        msg = st.text_input("Mensagem (Conciliação)", key="msg_conc")
        if st.button("Enviar (Conciliação)"):
            st.session_state["chat_conc"].append((papel, msg))
        for who, text in st.session_state["chat_conc"]:
            st.markdown(f"**{who}:** {text}")

    with tabs[1]:
        st.subheader("Instrução e Julgamento")
        st.write("Depoimentos, perguntas ao perito/testemunhas, etc.")
        if "chat_instr" not in st.session_state:
            st.session_state["chat_instr"] = []
        msg2 = st.text_input("Mensagem (Instrução)", key="msg_instr")
        if st.button("Enviar (Instrução)"):
            st.session_state["chat_instr"].append((papel, msg2))
        for who, text in st.session_state["chat_instr"]:
            st.markdown(f"**{who}:** {text}")


def main() -> None:
    st.set_page_config(
        page_title="PJe-Game - Dashboard Completo",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    client = get_supabase_client()

    if not st.session_state.get("logged_in"):
        id_logado = tela_login()
        if not id_logado:
            return
    else:
        id_logado = int(st.session_state.get("id_jogador", 6224))

    # Sidebar com perfil resumido
    with st.sidebar:
        st.header("Perfil")
        perfil = get_perfil(client, id_logado)
        if perfil:
            st.markdown(f"**ID:** `{id_logado}`")
            st.markdown(f"**Nome:** {perfil.get('nome_completo') or 'Elzio'}")
            st.markdown(f"**Cargo:** {perfil.get('cargo') or 'Junior'}")
            st.markdown(
                f"**Saldo:** `{float(perfil.get('honorarios_moedas', 0) or 0):.1f}` moedas"
            )
        else:
            st.warning("Perfil não encontrado no Supabase.")

        tela = st.radio(
            "Tela",
            options=["Home", "Processo", "Audiência"],
            index=0,
        )

    if tela == "Home":
        tela_home(client, id_logado)
    elif tela == "Processo":
        tela_processo(client, id_logado)
    elif tela == "Audiência":
        tela_audiencia(client, id_logado)


if __name__ == "__main__":
    main()

