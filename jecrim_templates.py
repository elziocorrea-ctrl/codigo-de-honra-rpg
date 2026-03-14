from __future__ import annotations

from datetime import datetime
from typing import Any


def _fmt_moedas(valor: float) -> str:
    v = float(valor or 0)
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def template_transacao_penal(valor_moedas: float) -> str:
    """
    Template básico de Transação Penal (Art. 76, Lei 9.099/95).
    """
    v_str = _fmt_moedas(valor_moedas)
    return (
        "O Ministério Público, com fulcro no Art. 76 da Lei 9.099/95, "
        "propõe a aplicação imediata de pena restritiva de direitos consistente no pagamento de cestas básicas "
        f"(convertidas em moedas do jogo) no valor de {v_str}, em favor do fundo social do Tribunal.\n\n"
        "Aceita a proposta, o feito será extinto sem instauração de ação penal, preservando-se a primariedade do acusado."
    )


def template_composicao_civil(valor_moedas: float) -> str:
    """
    Template de Composição Civil (Art. 74, Lei 9.099/95).
    """
    v_str = _fmt_moedas(valor_moedas)
    return (
        "As partes, em comum acordo, estabelecem a reparação do dano no valor de "
        f"{v_str}. A vítima renuncia expressamente ao direito de representação/queixa, "
        "requerendo a extinção do feito nos termos do Art. 74 da Lei 9.099/95."
    )


def template_suspensao_condicional(anos: int = 2) -> str:
    """
    Template de Suspensão Condicional do Processo (Art. 89, Lei 9.099/95).
    """
    anos = max(1, int(anos or 2))
    hoje = datetime.now().strftime("%d/%m/%Y")
    return (
        f"Proposta de Suspensão Condicional do Processo pelo prazo de {anos} ano(s), "
        "com fundamento no Art. 89 da Lei 9.099/95, mediante o cumprimento das seguintes condições:\n"
        "- proibição de frequentar determinados lugares indicados pelo Juízo; e\n"
        "- comparecimento mensal em juízo (check-in no jogo) para informar e justificar suas atividades.\n\n"
        f"Aceita a proposta, fica o processo suspenso a partir de {hoje}, com extinção da punibilidade em caso de cumprimento integral."
    )

