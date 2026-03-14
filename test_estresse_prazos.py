"""
Teste de Estresse: Motor de Prazos (Salto no Tempo Processual).

Valida sem esperar 3 dias reais:
1. Simulação de atraso: timestamp do prazo do Dono da Vez alterado para 75h atrás.
2. Multa: saldo do jogador (ID 6224) debitado em 100 moedas.
3. Certidão de Decurso de Prazo (Art. 223 CPC) inserida na timeline.
4. gc.collect() após processamento (protocolo LGPD).

Execute: python test_estresse_prazos.py
Requer: .env com SUPABASE_URL e SUPABASE_KEY (ou SUPABASE_SERVICE_ROLE_KEY).
"""

from __future__ import annotations

import gc
import os
import sys
from datetime import datetime, timedelta, timezone

# Garante que o projeto está no path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

from gerar_caso import get_supabase_client, ID_COLUNA_JOGADOR
import pje_engine
from pje_engine import (
    PRAZO_PRECLUSAO_HORAS,
    MULTA_DECURSO_PRAZO,
    aplicar_preclusao_automatica_se_expirou,
    verificar_preclusao_72h,
)

# Cuiabá UTC-4 (mesmo fuso usado no motor de prazos)
TZ_CUIABA = timezone(timedelta(hours=-4))

ID_JOGADOR_TESTE = 6224
HORAS_ATRASO_SIMULADO = 75  # Acima de 72h para disparar preclusão


def _prazo_75h_atras_iso() -> str:
    """Retorna o timestamp de 75 horas atrás em Cuiabá (ISO)."""
    agora = datetime.now(TZ_CUIABA)
    atras = agora - timedelta(hours=HORAS_ATRASO_SIMULADO)
    return atras.isoformat()


def _obter_saldo(client, id_jogador: int) -> float:
    """Obtém honorarios_moedas do perfil do jogador."""
    resp = client.table("perfis").select("honorarios_moedas").eq(ID_COLUNA_JOGADOR, id_jogador).limit(1).execute()
    if not resp.data:
        return 0.0
    return float(resp.data[0].get("honorarios_moedas") or 0)


def _obter_andamentos_com_certidao_decurso(client, processo_id: str) -> list:
    """Retorna linhas da timeline que contenham certidão de decurso/preclusão (Art. 223 CPC)."""
    try:
        resp = client.table("andamentos").select("movimentacao, data_hora").eq("processo_id", processo_id).execute()
        rows = resp.data or []
    except Exception:
        return []
    return [r for r in rows if r.get("movimentacao") and (
        "CERTIDÃO" in (r.get("movimentacao") or "") and (
            "DECURSO" in (r.get("movimentacao") or "") or "72h" in (r.get("movimentacao") or "") or "INTEMPESTIVIDADE" in (r.get("movimentacao") or "")
        )
    )]


def run_teste_estresse() -> bool:
    client = get_supabase_client()

    # 1) Processo de teste: onde o Dono da Vez é 6224 e ainda não sofreu decurso
    resp = (
        client.table("processos")
        .select("id, dono_da_vez, prazo_dono_vez_inicio, decurso_prazo_aplicado")
        .eq("dono_da_vez", ID_JOGADOR_TESTE)
        .execute()
    )
    processos = [p for p in (resp.data or []) if not p.get("decurso_prazo_aplicado")]
    if not processos:
        # Qualquer processo com id_autor ou id_reu = 6224; vamos definir dono_da_vez = 6224 e backdate
        resp2 = (
            client.table("processos")
            .select("id, id_autor, id_reu, decurso_prazo_aplicado")
            .or_(f"id_autor.eq.{ID_JOGADOR_TESTE},id_reu.eq.{ID_JOGADOR_TESTE}")
            .limit(5)
            .execute()
        )
        candidatos = [p for p in (resp2.data or []) if not p.get("decurso_prazo_aplicado")]
        if not candidatos:
            print("ERRO: Nenhum processo encontrado onde o jogador 6224 seja autor ou réu e sem decurso já aplicado.")
            return False
        proc = candidatos[0]
        processo_id = str(proc["id"])
        # Definir dono da vez = 6224 e prazo 75h atrás
        inicio_fake = _prazo_75h_atras_iso()
        client.table("processos").update({
            "dono_da_vez": ID_JOGADOR_TESTE,
            "prazo_dono_vez_inicio": inicio_fake,
            "decurso_prazo_aplicado": False,
        }).eq("id", processo_id).execute()
        print(f"[1] Processo de teste: {processo_id} — dono_da_vez=6224, prazo_dono_vez_inicio = 75h atrás.")
    else:
        proc = processos[0]
        processo_id = str(proc["id"])
        inicio_fake = _prazo_75h_atras_iso()
        client.table("processos").update({"prazo_dono_vez_inicio": inicio_fake}).eq("id", processo_id).execute()
        print(f"[1] Processo de teste: {processo_id} — prazo_dono_vez_inicio alterado para 75h atrás.")

    # Confirma que o prazo está expirado
    expirado, msg = verificar_preclusao_72h(processo_id, inicio_fake)
    if not expirado:
        print("ERRO: Esperado prazo expirado (75h > 72h). verificar_preclusao_72h retornou não expirado.")
        return False
    print(f"[2] Prazo expirado: {msg[:80]}...")

    saldo_antes = _obter_saldo(client, ID_JOGADOR_TESTE)
    print(f"[3] Saldo antes: {saldo_antes:.0f} moedas (ponto de partida esperado: 8.300).")

    # Aplicar preclusão automática (multa + certidão + passar a vez)
    resultado = aplicar_preclusao_automatica_se_expirou(processo_id, client)
    if not resultado:
        print("ERRO: aplicar_preclusao_automatica_se_expirou retornou None (esperado dict com aplicado=True).")
        return False
    print(f"[4] Preclusão aplicada: multa={resultado.get('multa')} moedas, id_dono_vez={resultado.get('id_dono_vez')}.")

    saldo_depois = _obter_saldo(client, ID_JOGADOR_TESTE)
    debite_esperado = MULTA_DECURSO_PRAZO  # 100
    debite_real = saldo_antes - saldo_depois
    if abs(debite_real - debite_esperado) > 0.01:
        print(f"ERRO: Saldo deveria cair 100 moedas. Antes={saldo_antes:.0f}, Depois={saldo_depois:.0f}, débito={debite_real:.0f}.")
        return False
    print(f"[5] Validação de multa: saldo caiu para {saldo_depois:.0f} moedas (débito de {debite_real:.0f}). OK.")

    certidoes = _obter_andamentos_com_certidao_decurso(client, processo_id)
    if not certidoes:
        print("ERRO: Nenhuma Certidão de Decurso de Prazo (Art. 223 CPC) encontrada na timeline.")
        return False
    print(f"[6] Certidão de Preclusão: inserida na timeline. Texto: {certidoes[-1].get('movimentacao', '')[:90]}... OK.")

    # Limpeza de memória (protocolo LGPD)
    gc.collect()
    print("[7] gc.collect() executado (destruição de dados temporários — LGPD).")

    print("\n--- Teste de estresse concluído com sucesso. ---")
    return True


if __name__ == "__main__":
    ok = run_teste_estresse()
    sys.exit(0 if ok else 1)
