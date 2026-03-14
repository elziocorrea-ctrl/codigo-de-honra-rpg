"""
Visualizador PJe (TJMT) — Timeline de Movimentações

- Cabeçalho: número do processo, classe judicial, assunto e partes (Autor/Réu/Juiz)
- Capa: status atual em destaque (com cor)
- Timeline: lista vertical (descendente) de andamentos/movimentações do Supabase
- Integração: destaca tarefas do id_jogador (dono_da_vez)

Observação:
- O projeto usa a tabela `andamentos` (migration 006_pje_andamentos_workflow.sql).
  Se você tiver uma tabela chamada `movimentacoes`, o componente tenta usar como fallback.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
import hashlib
from gerar_caso import get_supabase_client


ID_DESTAQUE_PADRAO = 6224


def _fmt_dt(v: Any) -> str:
    if not v:
        return "--/--/---- --:--"
    if isinstance(v, str):
        try:
            # ISO 8601
            dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
            return dt.strftime("%d/%m/%Y %H:%M")
        except Exception:
            return str(v)
    return str(v)


def _gerar_hash_autenticidade(id_jogador: int, numero_processo: str, data_hora_raw: Any) -> str:
    """
    Gera um hash SHA-256 curto para o selo de autenticidade digital,
    combinando ID do jogador, número do processo e timestamp da movimentação.
    """
    base = f"{id_jogador}|{numero_processo}|{data_hora_raw!s}"
    h = hashlib.sha256(base.encode("utf-8")).hexdigest()
    return h[:12]  # hash curto para exibição


def _status_badge(status: str) -> Tuple[str, str]:
    s = (status or "").upper().strip()
    if "CONCLUSO" in s or "SENTEN" in s:
        return ("#facc15", "#1f2937")  # amarelo
    if "PRAZO" in s or "CONTEST" in s:
        return ("#60a5fa", "#0b1220")  # azul
    if "AGUARDANDO_INICIAL" in s or "AGUARDANDO" in s:
        return ("#a78bfa", "#0b1220")  # roxo
    if not s:
        s = "SEM STATUS"
    return ("#34d399", "#06261b")  # verde default


def _buscar_processo(client: Any, processo_id: Optional[str], id_jogador: int) -> Dict[str, Any]:
    if processo_id:
        resp = client.table("processos").select("*").eq("id", processo_id).execute()
        if resp.data:
            return resp.data[0]
        raise RuntimeError("Processo não encontrado.")

    # Sem processo_id: pega o último processo do jogador
    resp = (
        client.table("processos")
        .select("*")
        .eq("id_jogador", id_jogador)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    if not resp.data:
        raise RuntimeError("Nenhum processo encontrado para este jogador.")
    return resp.data[0]


def _buscar_movimentacoes(client: Any, processo_id: str) -> List[Dict[str, Any]]:
    """
    Busca movimentações da timeline.
    Usa a tabela `andamentos`, criada pelas migrations do PJe-Game.
    """
    resp = (
        client.table("andamentos")
        .select("*")
        .eq("processo_id", processo_id)
        .order("data_hora", desc=True)
        .execute()
    )
    return resp.data or []


def render_pje_html(
    id_jogador: int = ID_DESTAQUE_PADRAO,
    processo_id: Optional[str] = None,
) -> str:
    """
    Renderiza uma página HTML no estilo PJe (TJMT) com cabeçalho, capa e timeline.
    Se processo_id não for informado, mostra o último processo do id_jogador.
    """
    client = get_supabase_client()
    proc = _buscar_processo(client, processo_id, id_jogador)
    pid = proc.get("id")
    if not pid:
        raise RuntimeError("Processo sem campo id.")

    movs = _buscar_movimentacoes(client, str(pid))

    numero = proc.get("numero_processo") or proc.get("numero") or proc.get("id") or "-"
    classe = proc.get("classe_judicial") or "Procedimento Comum"
    assunto = proc.get("assunto") or (proc.get("caso_descricao") or "Assunto não informado")

    id_autor = proc.get("id_autor") or proc.get("id_jogador")
    id_reu = proc.get("id_reu")
    id_juiz = proc.get("id_juiz")
    dono = proc.get("dono_da_vez")
    status = proc.get("status") or "AGUARDANDO_INICIAL"

    cor_fg, cor_bg = _status_badge(str(status))
    tarefa_eh_sua = str(dono) == str(id_jogador) and dono is not None

    def _linha_mov(m: Dict[str, Any]) -> str:
        dt_raw = m.get("data_hora") or m.get("created_at")
        dt = _fmt_dt(dt_raw)
        mov = (m.get("movimentacao") or m.get("andamento") or "").strip() or "Movimentação"
        resp = (m.get("responsavel") or "").strip() or "Sistema"
        tag = mov.upper()
        # Selo de Autenticidade: apenas para ações do jogador em destaque
        eh_elzio = "elzio" in resp.lower() or str(id_jogador) in resp
        selo_html = ""
        if eh_elzio:
            hash_curto = _gerar_hash_autenticidade(id_jogador, numero, dt_raw)
            selo_html = (
                "<div class='proto proto-hidden' data-auth='true'>"
                f"🔐 PROTOCOLO DIGITAL: {hash_curto} | ASSINADO POR: ELZIO (ID {id_jogador}). "
                "<span class='qr'>▣</span>"
                "</div>"
            )
        return (
            "<div class='mov'>"
            f"<div class='mov-dt'>{dt}</div>"
            f"<div class='mov-txt'>[{tag}]</div>"
            f"<div class='mov-resp'>{resp}</div>"
            f"{selo_html}"
            "</div>"
        )

    timeline = "".join(_linha_mov(m) for m in movs) or "<div class='hint'>Sem movimentações registradas.</div>"

    destaque = (
        "<div class='dono dono-sua-vez'>Dono da vez: VOCÊ (ID 6224)</div>"
        if tarefa_eh_sua
        else f"<div class='dono'>Dono da vez: {dono if dono is not None else '-'} </div>"
    )

    return f"""
<!doctype html>
<html lang="pt-br">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>PJe - Movimentações (TJMT) - {numero}</title>
    <style>
      body {{
        font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif;
        background: #f3f4f6;
        margin: 0;
        color: #111827;
      }}
      .topbar {{
        background: #0b1220;
        color: #e5e7eb;
        padding: 14px 18px;
        border-bottom: 3px solid #1f2937;
      }}
      .topbar .sigla {{ font-weight: 800; letter-spacing: 0.08em; }}
      .topbar .sub {{ color: #9ca3af; font-size: 0.9rem; margin-top: 2px; }}
      .wrap {{
        max-width: 980px;
        margin: 18px auto;
        padding: 0 14px 30px;
      }}
      .card {{
        background: #fff;
        border: 1px solid #e5e7eb;
        border-radius: 12px;
        overflow: hidden;
        box-shadow: 0 8px 22px rgba(17,24,39,0.06);
      }}
      .header {{
        padding: 16px 18px;
        border-bottom: 1px solid #e5e7eb;
      }}
      .proc-num {{
        font-size: 1.1rem;
        font-weight: 800;
      }}
      .meta {{
        margin-top: 10px;
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 10px 14px;
        font-size: 0.95rem;
      }}
      .meta .k {{ color: #6b7280; font-size: 0.85rem; }}
      .capa {{
        padding: 14px 18px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        background: #f9fafb;
        border-bottom: 1px solid #e5e7eb;
      }}
      .badge {{
        padding: 8px 12px;
        border-radius: 999px;
        font-weight: 800;
        background: {cor_bg};
        color: {cor_fg};
        border: 1px solid rgba(0,0,0,0.06);
        text-transform: uppercase;
        letter-spacing: 0.02em;
        font-size: 0.82rem;
        white-space: nowrap;
      }}
      .dono {{
        color: #374151;
        font-weight: 700;
      }}
      .dono-sua-vez {{
        color: #065f46;
        background: #d1fae5;
        padding: 8px 10px;
        border-radius: 10px;
        border: 1px solid #a7f3d0;
      }}
      .timeline {{
        padding: 16px 18px;
      }}
      .timeline h2 {{
        margin: 0 0 12px 0;
        font-size: 1rem;
        color: #111827;
      }}
      .mov {{
        display: grid;
        grid-template-columns: 165px 1fr 140px;
        gap: 10px;
        padding: 10px 10px;
        border-left: 4px solid #0ea5e9;
        background: #ffffff;
        border-radius: 10px;
        border: 1px solid #e5e7eb;
        margin-bottom: 10px;
      }}
      .mov-dt {{ color: #6b7280; font-variant-numeric: tabular-nums; }}
      .mov-txt {{ font-weight: 800; }}
      .mov-resp {{ color: #374151; text-align: right; }}
      .hint {{ color: #6b7280; font-size: 0.92rem; }}
      .proto {{
        margin-top: 4px;
        font-size: 0.8rem;
        color: #4b5563;
      }}
      .proto .qr {{
        margin-left: 6px;
        font-size: 0.9rem;
      }}
      .proto-hidden {{
        display: none;
      }}
      @media (max-width: 720px) {{
        .meta {{ grid-template-columns: 1fr; }}
        .mov {{ grid-template-columns: 1fr; }}
        .mov-resp {{ text-align: left; }}
      }}
    </style>
  </head>
  <body>
    <div class="topbar">
      <div class="sigla">PJe - TJMT</div>
      <div class="sub">Simulador de Movimentações / Timeline</div>
    </div>
    <div class="wrap">
      <div class="card">
        <div class="header">
          <div class="proc-num">Processo {numero}</div>
          <div class="meta">
            <div>
              <div class="k">Classe Judicial</div>
              <div>{classe}</div>
            </div>
            <div>
              <div class="k">Assunto</div>
              <div>{assunto}</div>
            </div>
            <div>
              <div class="k">Partes</div>
              <div>Autor: {id_autor if id_autor is not None else '-'} | Réu: {id_reu if id_reu is not None else '-'}</div>
            </div>
            <div>
              <div class="k">Juízo</div>
              <div>Juiz: {id_juiz if id_juiz is not None else '-'}</div>
            </div>
          </div>
        </div>
        <div class="capa">
          <div class="badge">{status}</div>
          {destaque}
        </div>
        <div class="timeline">
          <h2>Movimentações</h2>
          {timeline}
          <div class="hint" style="margin-top:10px;">
            Destaque do perfil: ID {id_jogador}. Tarefas são destacadas quando <code>dono_da_vez</code> = {id_jogador}.
          </div>
        </div>
      </div>
    </div>
    <script>
      // Selo de Autenticidade Digital:
      // Só exibe o protocolo se o Monitor de Digitação NÃO marcou suspeita de fraude.
      (function() {{
        try {{
          var suspeito = sessionStorage.getItem("peticao_suspeito_fraude") === "true";
          if (!suspeito) {{
            document.querySelectorAll(".proto-hidden[data-auth='true']").forEach(function(el) {{
              el.classList.remove("proto-hidden");
            }});
          }}
        }} catch (e) {{}}
      }})();
    </script>
  </body>
</html>
"""


if __name__ == "__main__":
    # Para uso rápido: imprime HTML no stdout
    print(render_pje_html())

