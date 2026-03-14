"""
PJe Engine — Gerenciador de Workflow de Estados do Processo.

Inclui:
- Motor de Ritos (Cível Lei 13.105/15, Criminal DL 3.689/41, Juizados Lei 9.099/95).
- Cronômetro de Preclusão 72h e Trava de Reincidência (Lei 9.099/95).
- Protocolo LGPD (DSI): anonimização e destruição de memória (gc.collect).
- Progressão (evolução de carreira, cartas surpresa, Selo Mestre da Conciliação).
- Dashboard de Auditoria (KPIs para ID 6224).
"""

from __future__ import annotations

import gc
import hashlib
import io
import re
import random
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from financeiro import atualizar_honorarios, calcular_sucumbencia
from gerar_caso import ID_COLUNA_JOGADOR, get_supabase_client


# --- Estados do processo (compatíveis com todos os ritos) ---
ESTADO_DISTRIBUIDO = "DISTRIBUIDO"
ESTADO_PETICAO_INICIAL = "PETICAO_INICIAL"
ESTADO_CONTESTACAO = "CONTESTACAO"
ESTADO_CONCLUSO_SENTENCA = "CONCLUSO_SENTENCA"
ESTADO_TRANSITADO_JULGADO = "TRANSITADO_JULGADO"
ESTADO_ENCERRADO_ACORDO = "ENCERRADO POR ACORDO"

BONUS_CELERIDADE_PERCENT = 0.10  # +10% de honorários
PRAZO_PRECLUSAO_HORAS = 72
MULTA_DECURSO_PRAZO = 100.0
XP_PROMOCAO_ADVOGADO = 1000
ACOES_PROMOCAO_ADVOGADO = 10
BONUS_SELO_MESTRE_CONCILIACAO = 1.2  # 1.2x XP para 5 acordos seguidos
ACORDOS_PARA_SELO_MESTRE = 5
ID_AUDITORIA = 6224

# --- JEC (Lei 9.099/95): regra de valor da causa por salários mínimos ---
# Observação: no jogo, "moedas" simulam R$ para fins de cálculo simplificado.
SALARIO_MINIMO_PADRAO = 1412.0
LIMITE_JEC_SM_SEM_ADV = 20
LIMITE_JEC_SM_COM_ADV = 40

# --- Assuntos CNJ (TPU simplificada) ---
ASSUNTOS_CNJ: Dict[str, Dict[str, Dict[str, int]]] = {
    "Direito Civil": {
        "Responsabilidade Civil": {
            "Indenização por Dano Moral": 10431,
            "Direito de Imagem": 10436,
            "Práticas Abusivas": 11871,
        },
        "Família": {
            "Alimentos": 5779,
            "Casamento": 5808,
        },
    },
    "Direito Penal": {
        "Crimes contra o Patrimônio": {
            "Estelionato": 3419,
            "Furto": 3388,
        },
    },
}

# Competência recomendada por ramo (para travas de distribuição)
COMPETENCIA_POR_RAMO: Dict[str, str] = {
    "Direito Civil": "CIVEL",
    "Direito Penal": "CRIMINAL",
}


def listar_ramos_assunto() -> List[str]:
    return sorted(ASSUNTOS_CNJ.keys())


def listar_areas_assunto(ramo: str) -> List[str]:
    return sorted(ASSUNTOS_CNJ.get(ramo, {}).keys())


def listar_assuntos_especificos(ramo: str, area: str) -> List[Tuple[str, int]]:
    d = ASSUNTOS_CNJ.get(ramo, {}).get(area, {})
    return sorted(d.items(), key=lambda x: x[0])


def avaliar_valor_jec(
    valor_causa: float,
    salario_minimo: float = SALARIO_MINIMO_PADRAO,
) -> Dict[str, Any]:
    """
    Regras JEC (Lei 9.099/95), simplificadas:
    - até 20 SM: advogado opcional
    - 20..40 SM: exige advogado
    - > 40 SM: excede JEC (renúncia ao excedente ou migração para Justiça Comum)
    """
    sm = max(1.0, float(salario_minimo or SALARIO_MINIMO_PADRAO))
    v = float(valor_causa or 0)
    qtd_sm = v / sm if sm else 0.0
    if qtd_sm <= LIMITE_JEC_SM_SEM_ADV:
        return {
            "faixa": "ate_20",
            "qtd_sm": qtd_sm,
            "advogado_obrigatorio": False,
            "excede_jec": False,
        }
    if qtd_sm <= LIMITE_JEC_SM_COM_ADV:
        return {
            "faixa": "20_a_40",
            "qtd_sm": qtd_sm,
            "advogado_obrigatorio": True,
            "excede_jec": False,
        }
    return {
        "faixa": "excede_40",
        "qtd_sm": qtd_sm,
        "advogado_obrigatorio": True,
        "excede_jec": True,
        "limite_valor_jec": LIMITE_JEC_SM_COM_ADV * sm,
    }


def atermar_relato_para_inicial_jec(
    relato_simples: str,
    *,
    valor_causa: float,
    autor_id: int,
    reu_id: int = -1,
    cidade: str = "Cuiabá/MT",
) -> str:
    """
    Atermação (texto simples -> petição inicial técnica).
    Sem áudio/IA externa: usa um template "legal tech" determinístico com campos essenciais.
    """
    relato = (relato_simples or "").strip()
    if not relato:
        return (
            "JUIZADO ESPECIAL CÍVEL\n\n"
            "Atermação (Lei 9.099/95): descreva o fato em linguagem simples para conversão em petição inicial.\n"
        )
    valor_str = f"{float(valor_causa or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"""JUIZADO ESPECIAL CÍVEL — COMARCA DE {cidade.upper()}

TERMO DE ATERMAÇÃO (Lei 9.099/95)

REQUERENTE (Autor): ID {autor_id}
REQUERIDO (Réu): ID {reu_id if reu_id is not None else "-"}

I. DOS FATOS (RELATO ORAL REDUZIDO A ESCRITO)
{relato}

II. DO DIREITO (SÍNTESE)
Aplicação da Lei 9.099/95, com princípios da oralidade, simplicidade, informalidade, economia processual e celeridade,
com estímulo prioritário à conciliação.

III. DOS PEDIDOS
1) A designação de audiência de conciliação, como núcleo do rito do Juizado Especial.
2) Não havendo acordo, o prosseguimento direto para instrução e julgamento, com apreciação das provas.
3) A condenação do requerido nos pedidos cabíveis ao caso concreto, conforme o relato e provas.

IV. DO VALOR DA CAUSA
Dá-se à causa o valor de {valor_str} (moedas).

Nesses termos, pede deferimento.
"""

# Motor de Recompensas e XP
XP_PETICAO_FUNDAMENTADA = 50
XP_BONUS_MERITO_AUTOR = 50
XP_POR_NIVEL = 500  # a cada 500 XP sobe 1 nível (Junior -> Pleno -> Sênior -> Sócio...)

# Progressão por nível (exibição/cargo) e limite de processos simultâneos
NIVEIS_CARGO = [
    "Junior",   # 0..499
    "Pleno",    # 500..999
    "Sênior",   # 1000..1499
    "Sócio",    # 1500..1999
]
LIMITE_PROCESSOS_POR_NIVEL = [1, 2, 3, 4]

# --- Motor de Ritos ---
RITO_CIVEL = "CIVEL"       # Lei 13.105/15 (CPC)
RITO_CRIMINAL = "CRIMINAL" # DL 3.689/41 (CPP)
RITO_JEC = "JEC"           # Juizado Especial Cível (até 40 salários) Lei 9.099/95
RITO_JECRIM = "JECRIM"     # Juizado Especial Criminal Lei 9.099/95

FASES_CIVEL = [
    # Rito Cível (Lei 13.105/15) — Justiça Comum
    "Petição Inicial (Art. 319 CPC)",
    "Citação",
    "Audiência de Conciliação (Art. 334 CPC)",
    "Contestação (Art. 335 CPC)",
    "Saneamento (Art. 357 CPC)",
    "Produção de Provas (Cartas)",
    "Sentença (Art. 485/489 CPC)",
]
FASES_CRIMINAL = [
    # Rito Criminal (DL 3.689/41) — Rito Comum
    "Denúncia pelo MP (Art. 41 CPP)",
    "Recebimento",
    "Resposta à Acusação (Art. 396 CPP)",
    "Audiência de Instrução e Julgamento (Art. 400 CPP)",
    "Alegações Finais",
    "Sentença (Art. 381 CPP)",
]
FASES_JEC = [
    "Inicial",
    "Composição Civil (Art. 74 Lei 9.099/95)",
    "Contestação",
    "Instrução",
    "Sentença",
]
FASES_JECRIM = [
    "Representação/Denúncia",
    "Transação Penal (Art. 76 Lei 9.099/95)",
    "Instrução",
    "Sentença",
]

RITOS_FASES: Dict[str, List[str]] = {
    RITO_CIVEL: FASES_CIVEL,
    RITO_CRIMINAL: FASES_CRIMINAL,
    RITO_JEC: FASES_JEC,
    RITO_JECRIM: FASES_JECRIM,
}

# --- BIBLIOTECA_LEGAL: fase_processual -> CPC/15, CPP, Lei 9.099/95 ---
BIBLIOTECA_LEGAL: Dict[str, Dict[str, Dict[str, Any]]] = {
    RITO_CIVEL: {
        "Petição Inicial": {
            "lei": "Lei 13.105/15 (CPC)",
            "artigos": ["Art. 319"],
            "texto_padrao": (
                "Requisitos da inicial (Art. 319, CPC):\n"
                "I – a qualificação das partes;\n"
                "II – a exposição dos fatos e dos fundamentos jurídicos do pedido;\n"
                "III – o pedido com as suas especificações;\n"
                "IV – a indicação do valor da causa;\n"
                "V – as provas com que o autor pretende demonstrar a verdade dos fatos;\n"
                "VI – a opção pela conciliação ou pela mediação.",
            ),
        },
        "Audiência de Conciliação": {
            "lei": "Lei 13.105/15 (CPC)",
            "artigos": ["Art. 334"],
            "texto_padrao": (
                "Estímulo à solução consensual (Art. 334, CPC).\n"
                "O juiz tentará, a qualquer tempo, conciliar as partes, aplicando-se às sessões de conciliação o disposto no Capítulo II deste Título.",
            ),
        },
        "Contestação": {
            "lei": "Lei 13.105/15 (CPC)",
            "artigos": ["Art. 335"],
            "texto_padrao": (
                "Ônus da impugnação específica (Art. 335, CPC).\n"
                "O réu alegará na contestação toda a matéria de defesa, expondo as razões de fato e de direito.",
            ),
        },
        "Saneamento e Organização": {
            "lei": "Lei 13.105/15 (CPC)",
            "artigos": ["Art. 357"],
            "texto_padrao": (
                "Delimitação das questões de fato e de direito (Art. 357, CPC).\n"
                "O juiz, ao proferir decisão saneadora, determinará com precisão as questões de fato e de direito a serem decididas.",
            ),
        },
        "Sentença": {
            "lei": "Lei 13.105/15 (CPC)",
            "artigos": ["Art. 485", "Art. 487"],
            "texto_padrao": (
                "Sentença: Art. 485 (sem resolução de mérito) ou Art. 487 (com resolução de mérito), CPC.\n"
                "Relatório, fundamentação e dispositivo, nos termos do Art. 489.",
            ),
        },
    },
    RITO_CRIMINAL: {
        "Denúncia": {
            "lei": "DL 3.689/41 (CPP)",
            "artigos": ["Art. 41"],
            "texto_padrao": (
                "Exposição do fato criminoso (Art. 41, CPP).\n"
                "A denúncia ou queixa conterá a exposição do fato criminoso com todas as suas circunstâncias.",
            ),
        },
        "Resposta à Acusação": {
            "lei": "DL 3.689/41 (CPP)",
            "artigos": ["Art. 396-A"],
            "texto_padrao": (
                "Arguição de preliminares e mérito (Art. 396-A, CPP).\n"
                "O defensor poderá arguir preliminares e mérito na resposta à acusação.",
            ),
        },
        "Absolvição Sumária": {
            "lei": "DL 3.689/41 (CPP)",
            "artigos": ["Art. 397"],
            "texto_padrao": (
                "Causas de exclusão de ilicitude ou punibilidade (Art. 397, CPP).\n"
                "O juiz poderá proferir sentença absolutória quando verificar causa de exclusão.",
            ),
        },
        "Audiência de Instrução": {
            "lei": "DL 3.689/41 (CPP)",
            "artigos": ["Art. 400"],
            "texto_padrao": (
                "Ordem de oitiva e interrogatório (Art. 400, CPP).\n"
                "A audiência de instrução seguirá a ordem: testemunhas, interrogatório do acusado.",
            ),
        },
        "Sentença": {
            "lei": "DL 3.689/41 (CPP)",
            "artigos": ["Art. 381"],
            "texto_padrao": (
                "Sentença (Art. 381, CPP): relatório, fundamentação e dispositivo.",
            ),
        },
    },
    RITO_JEC: {
        "Inicial": {
            "lei": "Lei 9.099/95",
            "artigos": ["Art. 319 CPC (aplicável)"],
            "texto_padrao": (
                "Juizado Especial Cível – Inicial nos termos do CPC, aplicável subsidiariamente (Lei 9.099/95).",
            ),
        },
        "Composição Civil (Art. 74 Lei 9.099/95)": {
            "lei": "Lei 9.099/95",
            "artigos": ["Art. 74"],
            "texto_padrao": (
                "Composição Civil (Art. 74, Lei 9.099/95): acordo sobre a reparação dos danos civis decorrentes da infração.",
            ),
        },
        "Recurso Inominado": {
            "lei": "Lei 9.099/95",
            "artigos": ["Art. 42"],
            "texto_padrao": (
                "Recurso Inominado (Art. 42, Lei 9.099/95): prazo de 10 dias para interposição.",
            ),
        },
    },
    RITO_JECRIM: {
        "Representação/Denúncia": {
            "lei": "Lei 9.099/95 c/c CPP",
            "artigos": ["Art. 41 CPP"],
            "texto_padrao": (
                "Representação ou denúncia nos Juizados Especiais Criminais (Lei 9.099/95).",
            ),
        },
        "Transação Penal (Art. 76 Lei 9.099/95)": {
            "lei": "Lei 9.099/95",
            "artigos": ["Art. 76"],
            "texto_padrao": (
                "Transação Penal nos termos do Art. 76 da Lei 9.099/95 – aplicação imediata de pena não privativa de liberdade. "
                "Proposta de transação penal fundada obrigatoriamente no Art. 76 da Lei 9.099/95.",
            ),
        },
        "Composição Civil (JECRIM)": {
            "lei": "Lei 9.099/95",
            "artigos": ["Art. 74"],
            "texto_padrao": (
                "Composição Civil (Art. 74, Lei 9.099/95): acordo sobre danos civis no âmbito do JECRIM.",
            ),
        },
        "Suspensão Condicional (SURSIS)": {
            "lei": "Lei 9.099/95",
            "artigos": ["Art. 89"],
            "texto_padrao": (
                "Suspensão condicional do processo (Art. 89, Lei 9.099/95): suspensão por 2 a 4 anos.",
            ),
        },
    },
}

# --- Templates para selectbox Fundamentação Legal (Papel Timbrado Digital) ---
TEMPLATES_FUNDAMENTACAO_LEGAL: Dict[str, str] = {
    "Petição Inicial Cível (Art. 319 CPC)": """EXCELENTÍSSIMO SENHOR DOUTOR JUIZ DE DIREITO DA __ VARA CÍVEL DA COMARCA DE CUIABÁ/MT.
ASSUNTO: Petição Inicial com fulcro no Art. 319 do CPC/15.
AUTOR: [NOME_ANONIMIZADO]
RÉU: [NOME_ANONIMIZADO]

Vem, respeitosamente, perante Vossa Excelência, propor a presente AÇÃO, expondo os fatos e fundamentos a seguir:

1. Dos Fatos: (Descreva o ocorrido em Cuiabá...)
2. Do Direito: Conforme o Art. 319, incisos III e IV...
3. Dos Pedidos: Requer a citação do réu e a procedência total.""",
    "Resposta à Acusação (Art. 396-A CPP)": """EXCELENTÍSSIMO SENHOR DOUTOR JUIZ DE DIREITO DA __ VARA CRIMINAL DE CUIABÁ/MT.
ASSUNTO: Resposta à Acusação (Art. 396-A do CPP).

O Acusado, por seu advogado, vem apresentar sua defesa prévia, arguindo preliminares e oferecendo justificações, nos termos do Rito Comum previsto no Decreto-Lei 3.689/41.

1. Das Preliminares: (Nulidades ou causas de extinção...)
2. Do Mérito: A improcedência da denúncia conforme Art. 397...
3. Dos Pedidos: Requer a absolvição.""",
    "Proposta de Transação Penal (Art. 76 Lei 9.099/95)": """MINISTÉRIO PÚBLICO DO ESTADO DE MATO GROSSO
ASSUNTO: Proposta de Transação Penal (Art. 76 da Lei 9.099/95).

O Ministério Público, considerando tratar-se de infração de menor potencial ofensivo, propõe a aplicação imediata de pena restritiva de direitos consistente no pagamento de cestas básicas (convertidas em moedas) no valor de [X], em favor do fundo social do Tribunal.

Fundamentação obrigatória: Art. 76 da Lei 9.099/95.""",
    "Termo de Audiência de Conciliação": """PODER JUDICIÁRIO DO ESTADO DE MATO GROSSO
COMARCA DE CUIABÁ - JUIZADOS ESPECIAIS / VARA CÍVEL
ASSUNTO: Termo de Homologação de Acordo (Art. 334 CPC / Art. 74 Lei 9.099/95).

Aos [DATA_ATUAL], nesta cidade de Cuiabá/MT, presentes as partes e o conciliador, as mesmas declaram que:

1. DA COMPOSIÇÃO: As partes, em comum acordo, estabelecem a reparação do dano/quitação da dívida no valor de [X moedas].
2. DO PAGAMENTO: O valor será transferido imediatamente do saldo do Réu para o Autor via sistema.
3. DA EXTINÇÃO: Com o cumprimento, a vítima renuncia ao direito de queixa/representação, requerendo a extinção do processo com resolução de mérito.

SENTENÇA: Homologo por sentença o acordo retro para que surta seus efeitos jurídicos. Arquive-se com baixa no PJe.""",
    "Sentença de Mérito (Template Automático)": """ESTADO DE MATO GROSSO - PODER JUDICIÁRIO
COMARCA DE CUIABÁ - JUÍZO DA __ VARA
ASSUNTO: Sentença com Resolução de Mérito (Art. 487, I, CPC / Art. 381 CPP).
PROCESSO Nº: [NÚMERO_GERADO]

1. RELATÓRIO: Trata-se de ação movida por [AUTOR] em face de [RÉU], ambos qualificados nos autos. As partes produziram provas e não houve conciliação.

2. FUNDAMENTAÇÃO: Analisando os fatos à luz do Artigo [ARTIGO_SELECIONADO], verifico que assiste razão à parte [AUTORA_REU]. A prova documental/testemunhal foi determinante para o convencimento deste juízo.

3. DISPOSITIVO: Ante o exposto, JULGO [PROCEDENTE_IMPROCEDENTE] o pedido inicial.
* Condenação: [VALOR_MOEDAS] a título de danos/penas.
* Honorários: Condeno a parte vencida ao pagamento de honorários advocatícios (Art. 85 CPC).

P.R.I. (Publique-se. Registre-se. Intime-se.)
Cuiabá/MT, [DATA_ATUAL].
Assinatura Digital (Hash): [HASH_TYPING_EFFECT]""",
}


def get_template_sentenca_merito(
    processo: Dict[str, Any],
    artigo: str = "487, I, CPC",
    procedente: bool = True,
) -> str:
    """
    Retorna o template de Sentença de Mérito preenchido com dados do processo.
    Inserido no Editor quando a fase decisória é atingida.
    """
    numero = processo.get("numero_processo") or str(processo.get("id", ""))[:8] or "[NÚMERO_GERADO]"
    autor = "Autor (ID {})".format(processo.get("id_autor") or "?")
    reu = "Réu (ID {})".format(processo.get("id_reu") or "?")
    valor = processo.get("valor_causa")
    valor_str = f"{valor:.0f} moedas" if valor is not None else "[VALOR_MOEDAS]"
    if valor is None:
        try:
            valor_str = f"{float(processo.get('valor_causa', 0) or 0):.0f} moedas"
        except Exception:
            valor_str = "[VALOR_MOEDAS]"
    data_atual = _agora_cuiaba().strftime("%d/%m/%Y")
    parte_vencedora = "autora" if procedente else "ré"
    julgado = "PROCEDENTE" if procedente else "IMPROCEDENTE"
    texto = TEMPLATES_FUNDAMENTACAO_LEGAL.get("Sentença de Mérito (Template Automático)", "")
    texto = (
        texto.replace("[NÚMERO_GERADO]", str(numero))
        .replace("[AUTOR]", autor)
        .replace("[RÉU]", reu)
        .replace("[ARTIGO_SELECIONADO]", artigo)
        .replace("[AUTORA_REU]", parte_vencedora)
        .replace("[PROCEDENTE_IMPROCEDENTE]", julgado)
        .replace("[VALOR_MOEDAS]", valor_str)
        .replace("[DATA_ATUAL]", data_atual)
    )
    # [HASH_TYPING_EFFECT] será preenchido na interface (hash exibido com typing effect abaixo do editor)
    texto = texto.replace("[HASH_TYPING_EFFECT]", "(gerado abaixo)")
    return texto


# --- Recurso Inominado (Art. 42 Lei 9.099/95) - habilitado apenas para o vencido ---
TEMPLATE_RECURSO_INOMINADO = """COLENDA TURMA RECURSAL DOS JUIZADOS ESPECIAIS DE CUIABÁ/MT
ASSUNTO: Razões do Recurso Inominado (Art. 42 da Lei 9.099/95).
PROCESSO ORIGINÁRIO Nº: [NÚMERO_GERADO]
RECORRENTE: [PARTE_VENCIDA]
RECORRIDO: [PARTE_VENCEDORA]

1. DA TEMPESTIVIDADE: O presente recurso é interposto dentro do prazo legal de 10 dias (Art. 42).
2. DO PREPARO: As custas recursais foram devidamente recolhidas (débito de moedas do saldo), sob pena de deserção.
3. DAS RAZÕES: A r. sentença de primeiro grau merece reforma, pois [FUNDAMENTO_DAS_CARTAS]. Requer o conhecimento e provimento do recurso para reformar a decisão.

Pede Deferimento.
Cuiabá/MT, [DATA_ATUAL].
Assinatura Digital (Hash): [HASH_TYPING_EFFECT]"""

TEMPLATE_CERTIDAO_TRANSITO = """PODER JUDICIÁRIO DO ESTADO DE MATO GROSSO
COMARCA DE CUIABÁ - SECRETARIA JUDICIÁRIA
ASSUNTO: Certidão de Trânsito em Julgado (Art. 502 CPC / Art. 389 CPP).

CERTIFICO que a r. sentença de fls. retro TRANSITOU EM JULGADO na data de [DATA_SISTEMA], em virtude do transcurso do prazo legal sem que as partes interpusessem qualquer recurso.

O processo encontra-se pronto para a fase de Cumprimento de Sentença ou Arquivamento Definitivo.

Cuiabá/MT, [DATA_ATUAL].
Selo de Autenticidade Digital: [HASH_TYPING_EFFECT]"""


def get_template_recurso_inominado(processo: Dict[str, Any], fundamento_cartas: str = "as provas documentais não foram valoradas corretamente") -> str:
    """Template habilitado apenas para o jogador vencido na sentença de mérito."""
    numero = processo.get("numero_processo") or str(processo.get("id", ""))[:8] or "[NÚMERO_GERADO]"
    id_vencedor = processo.get("id_vencedor_sentenca")
    id_autor = processo.get("id_autor")
    id_reu = processo.get("id_reu")
    if id_vencedor is None:
        id_vencedor = id_autor
    id_vencido = id_reu if id_vencedor == id_autor else id_autor
    parte_vencida = f"Recorrente (ID {id_vencido})"
    parte_vencedora = f"Recorrido (ID {id_vencedor})"
    data_atual = _agora_cuiaba().strftime("%d/%m/%Y")
    return (
        TEMPLATE_RECURSO_INOMINADO.replace("[NÚMERO_GERADO]", str(numero))
        .replace("[PARTE_VENCIDA]", parte_vencida)
        .replace("[PARTE_VENCEDORA]", parte_vencedora)
        .replace("[FUNDAMENTO_DAS_CARTAS]", fundamento_cartas)
        .replace("[DATA_ATUAL]", data_atual)
        .replace("[HASH_TYPING_EFFECT]", "(gerado abaixo)")
    )


def get_template_certidao_transito(processo: Dict[str, Any]) -> str:
    """Certidão gerada quando o prazo de 10 dias do Recurso Inominado se encerra sem manifestação."""
    data_sistema = _agora_cuiaba().strftime("%d/%m/%Y %H:%M")
    data_atual = _agora_cuiaba().strftime("%d/%m/%Y")
    texto = TEMPLATE_CERTIDAO_TRANSITO.replace("[DATA_SISTEMA]", data_sistema).replace("[DATA_ATUAL]", data_atual)
    texto = texto.replace("[HASH_TYPING_EFFECT]", "(gerado abaixo)")
    return texto


def verificar_prazo_recurso(processo: Dict[str, Any]) -> Tuple[bool, Optional[datetime]]:
    """
    Prazo de 10 dias (Lei 9.099/95) para interpor recurso.
    Retorna (dentro_prazo, data_limite). Se sentenca_em não existir, (False, None).
    """
    sentenca_em = processo.get("sentenca_em")
    if not sentenca_em:
        return False, None
    try:
        dt = datetime.fromisoformat(str(sentenca_em).replace("Z", "+00:00"))
    except Exception:
        return False, None
    dt_cuiaba = dt.astimezone(timezone(timedelta(hours=-4)))
    data_limite = dt_cuiaba + timedelta(days=PRAZO_RECURSO_DIAS)
    agora = _agora_cuiaba()
    return agora <= data_limite, data_limite


def _prazo_72h_apos_sentenca(processo: Dict[str, Any]) -> Tuple[bool, Optional[datetime]]:
    """
    Cronômetro de 72h (3 dias) após a sentença. Retorna (expirado, data_limite).
    Se 72h passaram sem recurso, gatilho para certidão automática.
    """
    sentenca_em = processo.get("sentenca_em")
    if not sentenca_em:
        return False, None
    try:
        dt = datetime.fromisoformat(str(sentenca_em).replace("Z", "+00:00"))
    except Exception:
        return False, None
    dt_cuiaba = dt.astimezone(timezone(timedelta(hours=-4)))
    data_limite = dt_cuiaba + timedelta(hours=PRAZO_72H_ARQUIVAMENTO)
    agora = _agora_cuiaba()
    return agora > data_limite, data_limite


def deve_emitir_certidao_automatica(processo: Dict[str, Any]) -> bool:
    """True se 72h após a sentença sem recurso e certidão ainda não emitida."""
    if processo.get("certidao_transito_emitida") or processo.get("recurso_interposto"):
        return False
    if not processo.get("sentenca_em"):
        return False
    expirado, _ = _prazo_72h_apos_sentenca(processo)
    return expirado


def tentar_emitir_certidao_automatica(processo_id: str, client: Optional[Any] = None) -> Optional[Dict[str, Any]]:
    """
    Gatilho de Arquivamento: se 72h (3 dias) zeraram após a sentença sem recurso,
    gera a Certidão de Trânsito em Julgado automaticamente.
    Retorna resultado de emitir_certidao_transito ou None se não emitiu.
    """
    if client is None:
        client = get_supabase_client()
    resp = client.table("processos").select("*").eq("id", processo_id).execute()
    if not resp.data:
        return None
    proc = resp.data[0]
    if not deve_emitir_certidao_automatica(proc):
        return None
    return emitir_certidao_transito(processo_id, client, auto_72h=True)


def protocolar_recurso_inominado(
    processo_id: str,
    id_recorrente: int,
    client: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Prazo e custas: cobra Preparo Recursal (500 moedas). Se saldo insuficiente, recurso Deserto.
    Efeito suspensivo: pagamento da condenação fica congelado até julgamento da Turma.
    Bônus 150 XP pelo recurso fundamentado.
    """
    if client is None:
        client = get_supabase_client()
    resp = client.table("processos").select("*").eq("id", processo_id).execute()
    if not resp.data:
        return {"erro": "Processo não encontrado", "recurso_deserto": False}
    proc = resp.data[0]
    if proc.get("recurso_interposto"):
        return {"erro": "Recurso já interposto", "recurso_deserto": False}
    dentro_prazo, _ = verificar_prazo_recurso(proc)
    if not dentro_prazo:
        return {"erro": "Prazo de 10 dias para recurso encerrado", "recurso_deserto": False}
    saldo_resp = client.table("perfis").select("honorarios_moedas").eq(ID_COLUNA_JOGADOR, id_recorrente).execute()
    saldo = 0.0
    if saldo_resp.data:
        saldo = float(saldo_resp.data[0].get("honorarios_moedas") or 0)
    if saldo < PREPARO_RECURSAL:
        client.table("processos").update({
            "recurso_deserto": True,
            "status": ESTADO_TRANSITADO_JULGADO,
        }).eq("id", processo_id).execute()
        registrar_movimentacao(
            processo_id,
            "RECURSO INOMINADO - DESERTO por falta de preparo (saldo insuficiente).",
            "Sistema",
            status_atual=ESTADO_TRANSITADO_JULGADO,
        )
        gc.collect()
        return {"recurso_deserto": True, "motivo": "Saldo insuficiente para preparo (500 moedas)"}
    atualizar_honorarios(id_recorrente, -PREPARO_RECURSAL, client)
    xp_resp = client.table("perfis").select("xp_total").eq(ID_COLUNA_JOGADOR, id_recorrente).execute()
    xp_atual = int(xp_resp.data[0].get("xp_total", 0) or 0) if xp_resp.data else 0
    client.table("perfis").update({"xp_total": xp_atual + XP_RECURSO_FUNDAMENTADO}).eq(ID_COLUNA_JOGADOR, id_recorrente).execute()
    client.table("processos").update({
        "recurso_interposto": True,
        "id_recorrente": id_recorrente,
        "status": ESTADO_RECURSO_INTERPOSTO,
        "pagamento_congelado": True,
    }).eq("id", processo_id).execute()
    registrar_movimentacao(
        processo_id,
        f"RECURSO INOMINADO INTERPOSTO (Art. 42 Lei 9.099/95). Preparo {PREPARO_RECURSAL:.0f} moedas. Efeito suspensivo - pagamento congelado. +{XP_RECURSO_FUNDAMENTADO} XP.",
        f"Recorrente (ID {id_recorrente})",
        status_atual=ESTADO_RECURSO_INTERPOSTO,
    )
    gc.collect()
    return {
        "recurso_deserto": False,
        "preparo_pago": PREPARO_RECURSAL,
        "xp_ganho": XP_RECURSO_FUNDAMENTADO,
        "pagamento_congelado": True,
    }


def julgar_recurso_turma(
    processo_id: str,
    manter_sentenca: bool,
    client: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Decisão da Turma: Mantida ou Reformada. Se reformada, o saldo da condenação volta para o recorrente
    (devolve honorários do vencedor ao recorrente).
    """
    if client is None:
        client = get_supabase_client()
    resp = client.table("processos").select("*").eq("id", processo_id).execute()
    if not resp.data:
        return {"erro": "Processo não encontrado"}
    proc = resp.data[0]
    if not proc.get("recurso_interposto"):
        return {"erro": "Nenhum recurso interposto"}
    id_vencedor = proc.get("id_vencedor_sentenca")
    id_recorrente = proc.get("id_recorrente") or (proc.get("id_autor") if id_vencedor == proc.get("id_reu") else proc.get("id_reu"))
    honorarios = float(proc.get("honorarios_sentenca") or 0)
    if manter_sentenca:
        client.table("processos").update({
            "status": ESTADO_TRANSITADO_JULGADO,
            "pagamento_congelado": False,
        }).eq("id", processo_id).execute()
        registrar_movimentacao(
            processo_id,
            "ACÓRDÃO DA TURMA RECURSAL - Recurso não provido. Sentença MANTIDA.",
            "Turma Recursal",
            status_atual=ESTADO_TRANSITADO_JULGADO,
        )
        gc.collect()
        return {"decisao": "MANTIDA", "recurso_provido": False}
    if honorarios > 0 and id_vencedor and id_vencedor > 0 and id_recorrente and id_recorrente > 0:
        atualizar_honorarios(id_vencedor, -honorarios, client)
        atualizar_honorarios(id_recorrente, honorarios, client)
    client.table("processos").update({
        "status": ESTADO_TRANSITADO_JULGADO,
        "venceu": True,
        "id_vencedor_sentenca": id_recorrente,
        "pagamento_congelado": False,
    }).eq("id", processo_id).execute()
    registrar_movimentacao(
        processo_id,
        f"ACÓRDÃO DA TURMA RECURSAL - Recurso PROVIDO. Sentença REFORMADA. Honorários de {honorarios:.0f} moedas devolvidos ao recorrente (ID {id_recorrente}).",
        "Turma Recursal",
        status_atual=ESTADO_TRANSITADO_JULGADO,
    )
    gc.collect()
    return {"decisao": "REFORMADA", "recurso_provido": True, "honorarios_devolvidos": honorarios}


def emitir_certidao_transito(
    processo_id: str,
    client: Optional[Any] = None,
    auto_72h: bool = False,
) -> Dict[str, Any]:
    """
    Emitida quando o prazo recursal se encerra sem recurso.
    - auto_72h=False: exige prazo de 10 dias (Lei 9.099/95) encerrado.
    - auto_72h=True: gatilho de arquivamento aos 72h (3 dias de jogo); ignora prazo de 10 dias.
    Libera saldo (pagamento_congelado=False) e soma +1 em Ações Concluídas do vencedor.
    """
    if client is None:
        client = get_supabase_client()
    resp = client.table("processos").select("*").eq("id", processo_id).execute()
    if not resp.data:
        return {"erro": "Processo não encontrado"}
    proc = resp.data[0]
    if proc.get("certidao_transito_emitida"):
        return {"ja_emitida": True}
    if proc.get("recurso_interposto"):
        return {"erro": "Recurso interposto; não emitir certidão"}
    if auto_72h:
        expirado_72h, _ = _prazo_72h_apos_sentenca(proc)
        if not expirado_72h:
            return {"erro": "72h não decorridas para emissão automática"}
    else:
        dentro_prazo, _ = verificar_prazo_recurso(proc)
        if dentro_prazo:
            return {"erro": "Prazo recursal ainda em aberto"}
    texto_cert = get_template_certidao_transito(proc)
    hash_cert = hashlib.sha256(f"{processo_id}|{texto_cert[:200]}".encode("utf-8")).hexdigest()[:16]
    registrar_movimentacao(
        processo_id,
        f"CERTIDÃO DE TRÂNSITO EM JULGADO (Art. 502 CPC). Processo pronto para Cumprimento de Sentença ou Arquivamento. Selo: {hash_cert}",
        "Secretaria Judiciária",
        status_atual=ESTADO_TRANSITADO_JULGADO,
    )
    id_vencedor = proc.get("id_vencedor_sentenca")
    update_proc = {"certidao_transito_emitida": True, "pagamento_congelado": False}
    client.table("processos").update(update_proc).eq("id", processo_id).execute()
    if id_vencedor and id_vencedor > 0:
        resp_p = client.table("perfis").select("acoes_concluidas").eq(ID_COLUNA_JOGADOR, id_vencedor).execute()
        acoes = int(resp_p.data[0].get("acoes_concluidas") or 0) + 1 if resp_p.data else 1
        client.table("perfis").update({"acoes_concluidas": acoes}).eq(ID_COLUNA_JOGADOR, id_vencedor).execute()
        # Bônus jurídico no encerramento por certidão
        try:
            aplicar_bonus_juridico_encerramento({**proc, "id": processo_id}, client)
        except Exception:
            pass
    gc.collect()
    return {"emitida": True, "hash_selo": hash_cert, "texto": texto_cert}


def cumprimento_sentenca(
    processo_id: str,
    client: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Cumprimento de Sentença: transfere o valor da causa (condenação) do vencido para o vencedor.
    - Credita valor_causa ao id_vencedor_sentenca.
    - Debita do vencido (id_autor ou id_reu) se tiver perfil; senão só credita o vencedor.
    - Evita executar duas vezes checando andamentos.
    """
    if client is None:
        client = get_supabase_client()
    resp = client.table("processos").select("*").eq("id", processo_id).execute()
    if not resp.data:
        raise RuntimeError("Processo não encontrado.")
    proc = resp.data[0]
    id_vencedor = proc.get("id_vencedor_sentenca")
    if not id_vencedor or int(id_vencedor) <= 0:
        # Fallback: coluna pode não ter sido gravada no update da sentença; inferir pela movimentação ou usar autor
        try:
            tabela = _tabela_movimentacoes(client)
            ands = (
                client.table(tabela)
                .select("movimentacao")
                .eq("processo_id", processo_id)
                .order("data_hora", desc=True)
                .limit(20)
                .execute()
            ).data or []
            for a in ands:
                mov = (a.get("movimentacao") or "")
                if "vencedor (ID " in mov:
                    m = re.search(r"vencedor \(ID (\d+)\)", mov)
                    if m:
                        id_vencedor = int(m.group(1))
                        break
        except Exception:
            pass
        if not id_vencedor or int(id_vencedor) <= 0:
            id_vencedor = int(proc.get("id_autor") or 0)
        if not id_vencedor or id_vencedor <= 0:
            raise RuntimeError("Processo sem vencedor definido (profera a sentença antes).")
    id_vencedor = int(id_vencedor)
    id_autor = int(proc.get("id_autor") or 0)
    id_reu = int(proc.get("id_reu") or -1)
    id_vencido = id_reu if id_vencedor == id_autor else id_autor

    # Evitar executar duas vezes: verificar se já existe movimentação de cumprimento
    try:
        tabela = _tabela_movimentacoes(client)
        andamentos = (
            client.table(tabela)
            .select("movimentacao")
            .eq("processo_id", processo_id)
            .execute()
        ).data or []
        for a in andamentos:
            mov = (a.get("movimentacao") or "").strip()
            if "Cumprimento de Sentença" in mov and "transferido" in mov.lower():
                return {"ja_realizado": True, "valor_transferido": 0}
    except Exception:
        pass

    valor_causa = float(proc.get("valor_causa") or 0)
    if valor_causa <= 0:
        valor_causa = 500.0  # valor simbólico para gameplay quando não há valor da causa

    # Saldo anterior do vencedor (para exibir em destaque na interface)
    saldo_anterior_vencedor = None
    try:
        r = client.table("perfis").select("honorarios_moedas").eq(ID_COLUNA_JOGADOR, id_vencedor).limit(1).execute()
        if r.data:
            saldo_anterior_vencedor = float(r.data[0].get("honorarios_moedas", 0) or 0)
    except Exception:
        pass

    # Creditar vencedor
    novo_saldo_vencedor = atualizar_honorarios(id_vencedor, valor_causa, client)

    # Debitar vencido apenas se tiver perfil (id > 0)
    if id_vencido and id_vencido > 0:
        try:
            atualizar_honorarios(id_vencido, -valor_causa, client)
        except Exception:
            pass  # perfil do vencido pode não existir; vencedor já foi creditado

    registrar_movimentacao(
        processo_id,
        f"Cumprimento de Sentença: valor de {valor_causa:.0f} moedas transferido ao vencedor (ID {id_vencedor}).",
        "Sistema",
        status_atual=ESTADO_TRANSITADO_JULGADO,
    )

    return {
        "valor_transferido": valor_causa,
        "id_vencedor": id_vencedor,
        "novo_saldo_vencedor": novo_saldo_vencedor,
        "saldo_anterior_vencedor": saldo_anterior_vencedor,
    }


def get_template_fundamentacao(chave: str, processo: Optional[Dict[str, Any]] = None) -> str:
    """
    Retorna o texto do template para o selectbox Fundamentação Legal.
    Substitui [DATA_ATUAL] pela data de Cuiabá.
    Se chave for Sentença de Mérito e processo for passado, preenche todos os campos.
    """
    if chave == "Sentença de Mérito (Template Automático)" and processo:
        return get_template_sentenca_merito(processo)
    texto = TEMPLATES_FUNDAMENTACAO_LEGAL.get(chave, "")
    if "[DATA_ATUAL]" in texto:
        texto = texto.replace("[DATA_ATUAL]", _agora_cuiaba().strftime("%d/%m/%Y"))
    return texto


def gerar_hash_selo_autenticidade(texto: str, id_jogador: int) -> str:
    """Gera hash (SHA-256 curto) para o Selo de Autenticidade Digital do documento."""
    base = f"{id_jogador}|{texto[:500]}|{_agora_cuiaba().isoformat()}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]


# Constantes para Termo de Audiência
HONORARIOS_ACORDO_ART334 = 800.0  # Bônus ao Advogado pelo incentivo à conciliação (Art. 334 CPC)
XP_BASE_ACORDO = 50
MULTIPLICADOR_XP_PRIMEIRA_AUDIENCIA = 2


def processar_termo_audiencia(
    processo_id: str,
    id_autor: int,
    id_reu: int,
    valor_acordo: float,
    id_advogado_conciliador: int,
    primeira_audiencia: bool,
    client: Any,
) -> Dict[str, Any]:
    """
    Gatilhos quando o Termo de Audiência é assinado:
    - Geração de valor: transfere valor_acordo do Réu para o Autor.
    - Bônus Conciliador: 800 moedas ao advogado (Art. 334 CPC).
    - Se 5º acordo seguido do jogador: is_master_conciliador e selo dourado.
    - XP de celeridade: dobra XP se acordo na primeira audiência.
    """
    # 1. Transferência entre partes (Réu -> Autor). Se Réu for NPC (id <= 0), só credita ao Autor.
    if id_reu and id_reu > 0:
        atualizar_honorarios(id_reu, -valor_acordo, client)
    atualizar_honorarios(id_autor, valor_acordo, client)
    # 2. Honorários de acordo (800 moedas ao advogado conciliador)
    atualizar_honorarios(id_advogado_conciliador, HONORARIOS_ACORDO_ART334, client)
    # 3. Acordos consecutivos e Selo Mestre (5º acordo)
    resp = client.table("perfis").select("acordos_consecutivos, xp_total, acoes_concluidas").eq(ID_COLUNA_JOGADOR, id_advogado_conciliador).execute()
    acordos = 0
    xp_atual = 0
    acoes_atual = 0
    if resp.data:
        acordos = int(resp.data[0].get("acordos_consecutivos") or 0)
        xp_atual = int(resp.data[0].get("xp_total") or 0)
        acoes_atual = int(resp.data[0].get("acoes_concluidas") or 0)
    acordos += 1
    xp_ganho = XP_BASE_ACORDO * (MULTIPLICADOR_XP_PRIMEIRA_AUDIENCIA if primeira_audiencia else 1)
    xp_novo = xp_atual + xp_ganho
    update_perfil: Dict[str, Any] = {"acordos_consecutivos": acordos, "xp_total": xp_novo, "acoes_concluidas": acoes_atual + 1}
    if acordos >= ACORDOS_PARA_SELO_MESTRE:
        update_perfil["is_master_conciliador"] = True
    client.table("perfis").update(update_perfil).eq(ID_COLUNA_JOGADOR, id_advogado_conciliador).execute()
    # 4. Processo encerrado e movimentação
    client.table("processos").update({
        "status": ESTADO_ENCERRADO_ACORDO,
        "valor_acordo": valor_acordo,
    }).eq("id", processo_id).execute()
    registrar_movimentacao(
        processo_id,
        "TERMO DE AUDIÊNCIA DE CONCILIAÇÃO HOMOLOGADO - Valor transferido entre partes. Honorários Art. 334 CPC.",
        "Sistema",
        status_atual=ESTADO_ENCERRADO_ACORDO,
    )
    # Bônus jurídico (encerramento por acordo): aplica se fundamentos foram confirmados no processo
    try:
        resp_proc = client.table("processos").select("*").eq("id", processo_id).limit(1).execute()
        if resp_proc.data:
            aplicar_bonus_juridico_encerramento(resp_proc.data[0], client)
    except Exception:
        pass
    return {
        "valor_transferido": valor_acordo,
        "honorarios_conciliador": HONORARIOS_ACORDO_ART334,
        "acordos_consecutivos": acordos,
        "is_master_conciliador": acordos >= ACORDOS_PARA_SELO_MESTRE,
        "xp_ganho": xp_ganho,
        "xp_total_novo": xp_novo,
    }


# Chaves normalizadas para busca por fase (nome exibido pode conter artigo entre parênteses)
_FASE_ALIAS: Dict[str, str] = {
    "Transação Penal": "Transação Penal (Art. 76 Lei 9.099/95)",
    "Composição Civil": "Composição Civil (Art. 74 Lei 9.099/95)",
    "Inicial (Art. 319 CPC)": "Petição Inicial",
    "Denúncia (Art. 41 CPP)": "Denúncia",
}


def _normalizar_fase(rito: str, fase: str) -> str:
    """Retorna chave canônica da fase para BIBLIOTECA_LEGAL."""
    fase = (fase or "").strip()
    if not fase:
        return ""
    if fase in _FASE_ALIAS:
        return _FASE_ALIAS[fase]
    for chave in BIBLIOTECA_LEGAL.get(rito, {}):
        if fase in chave or chave in fase:
            return chave
    return fase


def _exige_art76_jecrim(rito: str, fase: str) -> bool:
    """JECRIM: propostas de Transação Penal devem obrigatoriamente citar Art. 76 da Lei 9.099/95."""
    if rito != RITO_JECRIM:
        return False
    return "transação penal" in fase.lower() or "transacao penal" in fase.lower()


def validar_transacao_penal_jecrim(texto: str) -> Tuple[bool, str]:
    """
    Verificação JECRIM: propostas de Transação Penal devem obrigatoriamente citar o Art. 76 da Lei 9.099/95.
    Retorna (True, "") se válido; (False, mensagem_erro) caso contrário.
    """
    if not texto or not texto.strip():
        return False, "Texto vazio. A Transação Penal no JECRIM deve citar o Art. 76 da Lei 9.099/95."
    t = texto.strip().upper()
    if "ART. 76" not in t and "ART 76" not in t:
        return False, "Propostas de Transação Penal no JECRIM devem citar obrigatoriamente o Art. 76 da Lei 9.099/95."
    if "9.099/95" not in t and "9099/95" not in t:
        return False, "Cite a Lei 9.099/95 (Art. 76) na proposta de Transação Penal."
    return True, ""


def sugerir_fundamento(rito: str, fase: str) -> str:
    """
    Retorna o texto padrão para o Editor de Texto conforme BIBLIOTECA_LEGAL.
    Para JECRIM + Transação Penal, o texto inclui obrigatoriamente a citação ao Art. 76 da Lei 9.099/95.
    """
    rito = (rito or RITO_CIVEL).upper().strip()
    if rito not in BIBLIOTECA_LEGAL:
        rito = RITO_CIVEL
    fase_norm = _normalizar_fase(rito, fase)
    blocos = BIBLIOTECA_LEGAL.get(rito, {})
    entrada = blocos.get(fase_norm)
    if not entrada:
        for chave, val in blocos.items():
            if fase_norm in chave or (fase and fase in chave):
                entrada = val
                break
    if not entrada:
        return f"Fundamento não mapeado para rito {rito} e fase '{fase}'. Consulte a BIBLIOTECA_LEGAL."
    texto = entrada.get("texto_padrao", "")
    if _exige_art76_jecrim(rito, fase_norm or fase):
        if "Art. 76" not in texto or "9.099/95" not in texto:
            texto = (
                "Transação Penal nos termos do Art. 76 da Lei 9.099/95 – aplicação imediata de pena não privativa de liberdade. "
                "Proposta de transação penal fundada obrigatoriamente no Art. 76 da Lei 9.099/95.\n\n"
            ) + texto
    return texto


def confirmar_selecao_fundamento(
    processo_id: str,
    id_jogador: int,
    inicio_iso: str,
    fim_iso: Optional[str] = None,
) -> Optional[float]:
    """
    Ativa o bônus de 10% de recompensa (celeridade) quando o jogador confirma a seleção do fundamento.
    Retorna o valor do bônus aplicado ou None.
    """
    client = get_supabase_client()
    resp = client.table("processos").select("valor_causa").eq("id", processo_id).execute()
    if not resp.data:
        return None
    valor_causa = float(resp.data[0].get("valor_causa", 0) or 0)
    if valor_causa <= 0:
        return None
    suc = calcular_sucumbencia(valor_causa)
    base = suc["advogado"]
    return aplicar_bonus_celeridade(id_jogador, base, inicio_iso, fim_iso=fim_iso)


# Trava de Reincidência Lei 9.099/95: em Juizados, composição/transação têm efeitos específicos
BENEFICIO_9099_MAX_PROCESSOS = 5


def aplicar_trava_reincidencia_9099(id_jogador: int, processo_id: str, client: Any) -> None:
    """
    Registra que o jogador utilizou instituto da Lei 9.099/95 (Composição/Transação).
    Incrementa contador de benefícios recentes no perfil.
    """
    registrar_movimentacao(
        processo_id,
        "APLICADO INSTITUTO LEI 9.099/95 (Composição Civil ou Transação Penal) - Trava de Reincidência",
        "Sistema",
        status_atual=ESTADO_ENCERRADO_ACORDO,
    )

    if not id_jogador:
        return

    try:
        resp = (
            client.table("perfis")
            .select("ultimos_beneficios_9099")
            .eq(ID_COLUNA_JOGADOR, id_jogador)
            .limit(1)
            .execute()
        )
        atual = 0
        if resp.data:
            atual = int(resp.data[0].get("ultimos_beneficios_9099", 0) or 0)
        novo = atual + 1
        client.table("perfis").update({"ultimos_beneficios_9099": novo}).eq(ID_COLUNA_JOGADOR, id_jogador).execute()
    except Exception:
        pass


def pode_usar_beneficio_9099(id_jogador: int, client: Any) -> bool:
    """
    Verifica se o jogador pode receber Transação Penal/Suspensão novamente.
    Regra simplificada: se utilizou benefício nos últimos 5 processos, está bloqueado.
    """
    if not id_jogador:
        return False
    try:
        resp = (
            client.table("perfis")
            .select("ultimos_beneficios_9099, reu_reincidente")
            .eq(ID_COLUNA_JOGADOR, id_jogador)
            .limit(1)
            .execute()
        )
        if not resp.data:
            return True
        row = resp.data[0]
        if bool(row.get("reu_reincidente")):
            return False
        usados = int(row.get("ultimos_beneficios_9099", 0) or 0)
        return usados < BENEFICIO_9099_MAX_PROCESSOS
    except Exception:
        return True


def marcar_reu_reincidente(id_jogador: int, client: Any) -> None:
    """
    Marca o perfil como réu reincidente.
    Futuras penas em moedas podem ser ajustadas na aplicação que usa este flag.
    """
    if not id_jogador:
        return
    try:
        client.table("perfis").update({"reu_reincidente": True}).eq(ID_COLUNA_JOGADOR, id_jogador).execute()
    except Exception:
        pass


def consultar_antecedentes(id_reu: int, client: Any) -> Dict[str, Any]:
    """
    Consulta antecedentes simplificados:
    - reu_reincidente flag
    - ultimos_beneficios_9099
    """
    info: Dict[str, Any] = {
        "id_reu": id_reu,
        "reu_reincidente": False,
        "ultimos_beneficios_9099": 0,
    }
    if not id_reu:
        return info
    try:
        resp = (
            client.table("perfis")
            .select("reu_reincidente, ultimos_beneficios_9099")
            .eq(ID_COLUNA_JOGADOR, id_reu)
            .limit(1)
            .execute()
        )
        if resp.data:
            row = resp.data[0]
            info["reu_reincidente"] = bool(row.get("reu_reincidente"))
            info["ultimos_beneficios_9099"] = int(row.get("ultimos_beneficios_9099", 0) or 0)
    except Exception:
        pass
    return info


def gerar_certidao_narrativa(user_id: int, client: Optional[Any] = None) -> str:
    """
    Gera Certidão Narrativa de Antecedentes Criminais para o jogador (réu).

    Estrutura:
    - Cabeçalho institucional TJMT
    - Processos criminais/JECRIM ativos
    - Transações Penais / Composições / Suspensões
    - Condenações transitadas em julgado
    - Fechamento com data e selo digital
    """
    if client is None:
        client = get_supabase_client()

    user_id = int(user_id or 0)
    hoje = _agora_cuiaba().strftime("%d/%m/%Y")

    # 1) Flag de reincidência e contador de benefícios
    ant = consultar_antecedentes(user_id, client)
    reincidente = bool(ant.get("reu_reincidente"))
    usados_9099 = int(ant.get("ultimos_beneficios_9099", 0) or 0)

    # 2) Processos criminais (CRIMINAL / JECRIM) em que seja réu
    try:
        resp_proc = (
            client.table("processos")
            .select("id, rito, status, sentenca_em, certidao_transito_emitida")
            .eq("id_reu", user_id)
            .execute()
        )
        processos = resp_proc.data or []
    except Exception:
        processos = []

    ativos: List[str] = []
    condenacoes: List[str] = []

    for p in processos:
        rito = (p.get("rito") or "").upper()
        if rito not in (RITO_CRIMINAL, RITO_JECRIM):
            continue
        pid = p.get("id")
        status = (p.get("status") or "").upper()
        sentenca_em = p.get("sentenca_em")
        cert = bool(p.get("certidao_transito_emitida"))
        linha_base = f"Processo {pid} – Rito {rito} – Status: {status}"
        if "TRANSITADO" in status or cert:
            data_txt = ""
            if sentenca_em:
                try:
                    dt = datetime.fromisoformat(str(sentenca_em).replace("Z", "+00:00"))
                    data_txt = dt.strftime("%d/%m/%Y")
                except Exception:
                    data_txt = str(sentenca_em)
            condenacoes.append(f"{linha_base} – sentença transitada em {data_txt}.")
        else:
            ativos.append(linha_base + ".")

    # 3) Andamentos com Transação/Composição/Suspensão (benefícios 9.099)
    beneficios: List[str] = []
    try:
        ids_proc = [p.get("id") for p in processos if p.get("id")]
        if ids_proc:
            resp_and = (
                client.table("andamentos")
                .select("processo_id, data_hora, movimentacao")
                .in_("processo_id", ids_proc)
                .order("data_hora", desc=False)
                .execute()
            )
            movs = resp_and.data or []
        else:
            movs = []
    except Exception:
        movs = []

    for m in movs:
        texto = (m.get("movimentacao") or "").upper()
        if any(chave in texto for chave in ["TRANSAÇÃO PENAL", "COMPOSIÇÃO CIVIL", "SUSPENSÃO CONDICIONAL"]):
            pid = m.get("processo_id")
            dt_txt = _fmt_dt(m.get("data_hora"))
            beneficios.append(f"Processo {pid} – {m.get('movimentacao', '').strip()} – em {dt_txt}.")

    # 4) Montagem do texto
    linhas: List[str] = []
    linhas.append("ESTADO DE MATO GROSSO - PODER JUDICIÁRIO")
    linhas.append("CERTIDÃO DE ANTECEDENTES CRIMINAIS")
    linhas.append("")
    linhas.append(f"Certifico para os devidos fins que, após consulta ao histórico do usuário ID {user_id}:")
    linhas.append("")

    # Processos ativos
    if ativos:
        linhas.append("1) Processos criminais/JECRIM em curso:")
        for l in ativos:
            linhas.append(f"   - {l}")
    else:
        linhas.append("1) Não constam processos criminais/JECRIM ativos em nome do usuário.")
    linhas.append("")

    # Benefícios 9.099
    if beneficios:
        linhas.append("2) Benefícios da Lei 9.099/95 (Transação Penal, Composição Civil, Suspensão Condicional):")
        for b in beneficios:
            linhas.append(f"   - {b}")
        linhas.append(
            f"   Observação: o sistema registra {usados_9099} utilização(ões) recente(s) de benefícios 9.099 para fins de requisito temporal."
        )
    else:
        linhas.append("2) Não constam benefícios da Lei 9.099/95 concedidos ao usuário nos registros consultados.")
    linhas.append("")

    # Condenações
    if condenacoes:
        if reincidente:
            linhas.append("3) Condenações criminais com trânsito em julgado (RÉU REINCIDENTE):")
        else:
            linhas.append("3) Condenações criminais com trânsito em julgado:")
        for c in condenacoes:
            linhas.append(f"   - {c}")
    else:
        linhas.append("3) Não constam condenações criminais transitadas em julgado em nome do usuário.")
    linhas.append("")

    rodape = f"Nada mais consta. Cuiabá/MT, {hoje}."
    # Selo de autenticidade (hash aleatório)
    hash_selo = gerar_hash_selo_autenticidade(rodape, user_id)
    linhas.append(rodape)
    linhas.append(f"Selo de Autenticidade Digital: {hash_selo}")

    texto = "\n".join(linhas)

    if reincidente:
        # Destacar trecho em negrito/vermelho (para uso em markdown/HTML)
        texto = texto.replace(
            "RÉU REINCIDENTE",
            "<span style='color:#ff5252; font-weight:bold;'>RÉU REINCIDENTE</span>",
        )

    return texto


def homologar_composicao_civil_jecrim(
    processo_id: str,
    id_autor: int,
    id_reu: int,
    valor_moedas: float,
    client: Any,
) -> Dict[str, Any]:
    """
    JECRIM – Composição Civil (Art. 74, Lei 9.099/95).

    Efeitos no jogo:
    - Transfere moedas do Réu para o Autor.
    - Extingue o processo como ENCERRADO POR ACORDO.
    - Aplica trava de reincidência (Lei 9.099/95).
    """
    valor = max(0.0, float(valor_moedas or 0))
    if valor > 0 and id_reu and id_reu > 0:
        atualizar_honorarios(id_reu, -valor, client)
    if valor > 0 and id_autor and id_autor > 0:
        atualizar_honorarios(id_autor, valor, client)

    payload = {
        "status": ESTADO_ENCERRADO_ACORDO,
        "decurso_prazo_aplicado": True,
    }
    client.table("processos").update(payload).eq("id", processo_id).execute()

    registrar_movimentacao(
        processo_id,
        f"COMPOSIÇÃO CIVIL HOMOLOGADA (Art. 74 Lei 9.099/95) no valor de {valor:.0f} moedas. Extinção do processo.",
        f"Juizado Especial Criminal",
        status_atual=ESTADO_ENCERRADO_ACORDO,
    )
    try:
        aplicar_trava_reincidencia_9099(id_reu, processo_id, client)
    except Exception:
        pass
    return {
        "valor_transferido": valor,
        "id_autor": id_autor,
        "id_reu": id_reu,
    }


def aplicar_transacao_penal_jecrim(
    processo_id: str,
    id_acusado: int,
    modo: str,
    valor_moedas: float,
    perda_xp: int,
    client: Any,
) -> Dict[str, Any]:
    """
    Transação Penal (Art. 76, Lei 9.099/95).

    - modo == 'moedas': debita valor do acusado.
    - modo == 'servicos': aplica perda temporária de XP.
    Em ambos os casos, extingue o processo e aplica trava de reincidência.
    """
    modo = (modo or "").lower()
    valor = max(0.0, float(valor_moedas or 0))
    perda = max(0, int(perda_xp or 0))

    if modo == "moedas" and valor > 0 and id_acusado and id_acusado > 0:
        atualizar_honorarios(id_acusado, -valor, client)
        descricao = f"Transação Penal homologada: pagamento de {valor:.0f} moedas (Art. 76 Lei 9.099/95)."
    elif modo == "servicos" and perda > 0 and id_acusado and id_acusado > 0:
        try:
            resp = (
                client.table("perfis")
                .select("xp_total")
                .eq(ID_COLUNA_JOGADOR, id_acusado)
                .limit(1)
                .execute()
            )
            if resp.data:
                xp_atual = int(resp.data[0].get("xp_total", 0) or 0)
                novo_xp = max(0, xp_atual - perda)
                client.table("perfis").update({"xp_total": novo_xp}).eq(ID_COLUNA_JOGADOR, id_acusado).execute()
        except Exception:
            pass
        descricao = f"Transação Penal homologada: prestação de serviços (perda de {perda} XP) (Art. 76 Lei 9.099/95)."
    else:
        descricao = "Transação Penal homologada nos termos do Art. 76 da Lei 9.099/95."

    client.table("processos").update({"status": ESTADO_ENCERRADO_ACORDO}).eq("id", processo_id).execute()
    registrar_movimentacao(
        processo_id,
        descricao + " Processo extinto sem denúncia.",
        f"Juizado Especial Criminal",
        status_atual=ESTADO_ENCERRADO_ACORDO,
    )
    try:
        aplicar_trava_reincidencia_9099(id_acusado, processo_id, client)
    except Exception:
        pass
    return {
        "modo": modo,
        "valor_moedas": valor,
        "perda_xp": perda,
    }

# --- Cartas Surpresa (eventos aleatórios do Direito Brasileiro) ---
EVENTOS_SURPRESA = [
    "Indisponibilidade temporária do PJe - prazo prorrogado em 24h",
    "Fato novo nos autos - juntada de documento relevante",
    "Jurisprudência favorável citada pela parte - peso probatório reforçado",
    "Perícia designada - aguardando laudo",
    "Testemunha arrolada - intimação para audiência",
    "Recurso de ofício conhecido - processo sobe à 2ª instância",
]
FATOR_ESTABILIDADE_MAGISTRADO = 0.10   # 10% de "azar" para Juiz
FATOR_ESTABILIDADE_BACHAREL = 0.50      # 50% para Advogado/Estagiário
CHANCE_BASE_CARTA_SURPRESA = 0.15       # 15% gatilho base


def _agora_cuiaba() -> datetime:
    """
    Retorna datetime com fuso de Cuiabá (aprox. UTC-4, sem tratar horário de verão).
    """
    return datetime.now(timezone(timedelta(hours=-4)))


# --- Biblioteca interna: AÇÃO -> fundamento/artigos (sugestão automática) ---
ACAO_PROTOCOLAR_INICIAL = "Protocolar Inicial"
ACAO_CONTESTACAO = "Contestação"
ACAO_RESPOSTA_ACUSACAO = "Resposta à Acusação"
ACAO_AUDIENCIA_CONCILIACAO = "Audiência de Conciliação"
ACAO_SANEAMENTO = "Saneamento"
ACAO_AIJ = "Audiência de Instrução e Julgamento"

FUNDAMENTOS_POR_ACAO: Dict[str, Dict[str, str]] = {
    RITO_CIVEL: {
        ACAO_PROTOCOLAR_INICIAL: "Petição Inicial",
        ACAO_AUDIENCIA_CONCILIACAO: "Audiência de Conciliação",
        ACAO_CONTESTACAO: "Contestação",
        ACAO_SANEAMENTO: "Saneamento e Organização",
    },
    RITO_CRIMINAL: {
        "Denúncia": "Denúncia",
        ACAO_RESPOSTA_ACUSACAO: "Resposta à Acusação",
        "Absolvição Sumária": "Absolvição Sumária",
        ACAO_AIJ: "Audiência de Instrução",
    },
}


def sugerir_fundamento_por_acao(rito: str, acao: str) -> str:
    """
    Sugere fundamento conforme ação clicada.
    Ex.: 'Protocolar Inicial' -> Art. 319 CPC; 'Contestação' -> Art. 335 CPC; 'Resposta à Acusação' -> Art. 396-A CPP.
    """
    rito = (rito or RITO_CIVEL).upper().strip()
    fase = FUNDAMENTOS_POR_ACAO.get(rito, {}).get(acao)
    if not fase:
        return ""
    return sugerir_fundamento(rito, fase)


def _agora_iso() -> str:
    return _agora_cuiaba().isoformat()


def obter_ultimo_movimento_iso(processo_id: str, client: Optional[Any] = None) -> Optional[str]:
    """
    Retorna o timestamp ISO do último movimento (andamentos.data_hora) do processo.
    Fallback: processos.prazo_dono_vez_inicio ou processos.sentenca_em.
    """
    if client is None:
        client = get_supabase_client()
    try:
        resp = (
            client.table("andamentos")
            .select("data_hora")
            .eq("processo_id", processo_id)
            .order("data_hora", desc=True)
            .limit(1)
            .execute()
        )
        if resp.data and resp.data[0].get("data_hora"):
            return str(resp.data[0]["data_hora"])
    except Exception:
        pass
    try:
        resp_p = client.table("processos").select("prazo_dono_vez_inicio, sentenca_em").eq("id", processo_id).limit(1).execute()
        if resp_p.data:
            return str(resp_p.data[0].get("prazo_dono_vez_inicio") or resp_p.data[0].get("sentenca_em") or "")
    except Exception:
        pass
    return None


def calcular_horas_restantes_preclusao_por_movimento(ultimo_mov_iso: Optional[str]) -> Optional[float]:
    """
    Contagem regressiva de 72h baseada no carimbo do último movimento (Art. 223 CPC / Art. 798 CPP).
    """
    if not ultimo_mov_iso:
        return None
    try:
        dt = datetime.fromisoformat(str(ultimo_mov_iso).replace("Z", "+00:00"))
    except Exception:
        return None
    dt_cuiaba = dt.astimezone(timezone(timedelta(hours=-4)))
    fim = dt_cuiaba + timedelta(hours=PRAZO_PRECLUSAO_HORAS)
    delta = fim - _agora_cuiaba()
    return max(0.0, round(delta.total_seconds() / 3600.0, 2))


def marcar_fundamento_usado(processo_id: str, id_jogador: int, artigo: str, client: Optional[Any] = None) -> None:
    """Registra que o jogador usou fundamento (para bônus jurídico no encerramento)."""
    if client is None:
        client = get_supabase_client()
    payload: Dict[str, Any] = {
        "fundamentos_confirmados": True,
        "fundamento_ultimo_artigo": artigo,
        "fundamento_confirmado_em": _agora_iso(),
        "fundamento_confirmado_por": id_jogador,
    }
    try:
        client.table("processos").update(payload).eq("id", processo_id).execute()
    except Exception:
        # se colunas não existirem, ignora (migrations adicionam)
        pass


XP_ENCERRAMENTO_BASE = 200


def aplicar_bonus_juridico_encerramento(processo: Dict[str, Any], client: Any) -> Optional[Dict[str, Any]]:
    """
    Bônus Jurídico: se fundamentos confirmados, aplica +10% em XP e moedas no encerramento do processo.
    - Moedas: 10% de honorarios_sentenca (se existir)
    - XP: 10% de XP_ENCERRAMENTO_BASE
    Aplica uma vez (bonus_juridico_aplicado).
    """
    if not processo.get("fundamentos_confirmados"):
        return None
    if processo.get("bonus_juridico_aplicado"):
        return None
    id_vencedor = processo.get("id_vencedor_sentenca")
    if not id_vencedor or int(id_vencedor) <= 0:
        return None
    honorarios = float(processo.get("honorarios_sentenca") or 0)
    bonus_moedas = round(honorarios * 0.10, 2) if honorarios > 0 else 0.0
    bonus_xp = int(round(XP_ENCERRAMENTO_BASE * 0.10))
    if bonus_moedas:
        atualizar_honorarios(int(id_vencedor), bonus_moedas, client)
    # XP
    resp = client.table("perfis").select("xp_total").eq(ID_COLUNA_JOGADOR, int(id_vencedor)).execute()
    xp_atual = int(resp.data[0].get("xp_total") or 0) if resp.data else 0
    client.table("perfis").update({"xp_total": xp_atual + bonus_xp}).eq(ID_COLUNA_JOGADOR, int(id_vencedor)).execute()
    try:
        client.table("processos").update({"bonus_juridico_aplicado": True}).eq("id", processo.get("id")).execute()
    except Exception:
        pass
    return {"bonus_moedas": bonus_moedas, "bonus_xp": bonus_xp, "id_vencedor": int(id_vencedor)}


def get_fases_por_rito(rito: str) -> List[str]:
    """Retorna a lista de fases do rito (Cível, Criminal, JEC, JECRIM)."""
    return RITOS_FASES.get(rito, FASES_CIVEL)


def sortear_carta_surpresa(cargo: str) -> Optional[str]:
    """
    Gatilho de 15% (ajustado pelo Fator de Estabilidade).
    Magistrados 10% de azar, Bacharéis 50%.
    """
    chance = CHANCE_BASE_CARTA_SURPRESA
    if cargo and "Juiz" in cargo:
        chance = FATOR_ESTABILIDADE_MAGISTRADO
    elif cargo and ("Advogado" in cargo or "Estagiário" in cargo or "Bacharel" in cargo):
        chance = FATOR_ESTABILIDADE_BACHAREL
    if random.random() > chance:
        return None
    return random.choice(EVENTOS_SURPRESA)


def calcular_prazo_72h(inicio_iso: str) -> datetime:
    """Calcula o prazo de 72h (3 dias) para preclusão do Dono da Vez (Cuiabá)."""
    dt = datetime.fromisoformat(inicio_iso.replace("Z", "+00:00"))
    dt_cuiaba = dt.astimezone(timezone(timedelta(hours=-4)))
    return dt_cuiaba + timedelta(hours=PRAZO_PRECLUSAO_HORAS)


def verificar_preclusao_72h(processo_id: str, inicio_dono_vez_iso: Optional[str]) -> Tuple[bool, Optional[str]]:
    """
    Verifica se o prazo de 72h do Dono da Vez expirou.
    Retorna (expirado, mensagem).
    """
    if not inicio_dono_vez_iso:
        return False, None
    fim_prazo = calcular_prazo_72h(inicio_dono_vez_iso)
    agora = _agora_cuiaba()
    if agora > fim_prazo:
        return True, f"CERTIDÃO DE DECURSO DE PRAZO - Preclusão em {fim_prazo.isoformat()}"
    return False, None


def calcular_horas_restantes_preclusao(inicio_dono_vez_iso: Optional[str]) -> Optional[float]:
    """
    Retorna horas restantes até a preclusão (72h). Se não houver início, retorna None.
    """
    if not inicio_dono_vez_iso:
        return None
    try:
        dt = datetime.fromisoformat(str(inicio_dono_vez_iso).replace("Z", "+00:00"))
    except Exception:
        return None
    dt_cuiaba = dt.astimezone(timezone(timedelta(hours=-4)))
    fim = dt_cuiaba + timedelta(hours=PRAZO_PRECLUSAO_HORAS)
    delta = fim - _agora_cuiaba()
    return max(0.0, round(delta.total_seconds() / 3600.0, 2))


def aplicar_preclusao_automatica_se_expirou(processo_id: str, client: Optional[Any] = None) -> Optional[Dict[str, Any]]:
    """
    Se o prazo de 72h do Dono da Vez expirou, aplica automaticamente:
    - multa de 100 moedas
    - perda da vez (passa o bastão)
    Evita reaplicar se o processo já estiver marcado como decurso aplicado.
    Retorna um dict com detalhes quando aplicar; None se nada foi feito.
    """
    if client is None:
        client = get_supabase_client()
    resp = client.table("processos").select("id, dono_da_vez, prazo_dono_vez_inicio, decurso_prazo_aplicado").eq("id", processo_id).execute()
    if not resp.data:
        return None
    proc = resp.data[0]
    if proc.get("decurso_prazo_aplicado"):
        return None
    expirado, _ = verificar_preclusao_72h(processo_id, proc.get("prazo_dono_vez_inicio"))
    if not expirado:
        return None
    id_dono = proc.get("dono_da_vez")
    if id_dono is None:
        return None
    multa = aplicar_multa_decurso_prazo(processo_id, int(id_dono), client)
    try:
        client.table("processos").update({"decurso_prazo_aplicado": True}).eq("id", processo_id).execute()
    except Exception:
        # se a coluna não existir, não bloqueia o fluxo (a UI pode evitar duplicação)
        pass
    gc.collect()
    return {"aplicado": True, "multa": multa, "id_dono_vez": int(id_dono)}


def aplicar_multa_decurso_prazo(processo_id: str, id_dono_vez: int, client: Any) -> float:
    """
    Aplica multa de 100 moedas por decurso de prazo (72h) e registra movimentação.
    Passa a vez ao próximo (lado contrário). Retorna valor da multa.
    """
    atualizar_honorarios(id_dono_vez, -MULTA_DECURSO_PRAZO, client)
    registrar_movimentacao(
        processo_id,
        f"CERTIDÃO DE INTEMPESTIVIDADE - Prazo (72h) expirado. Multa de {MULTA_DECURSO_PRAZO} moedas aplicada ao ID {id_dono_vez}.",
        "Sistema",
        status_atual="DECURSO_DE_PRAZO",
    )
    # Passar dono_da_vez para o outro polo (simplificado: se era autor, vira réu e vice-versa)
    resp = client.table("processos").select("id_autor, id_reu").eq("id", processo_id).execute()
    if resp.data:
        proc = resp.data[0]
        id_autor, id_reu = proc.get("id_autor"), proc.get("id_reu")
        novo_dono = id_reu if id_dono_vez == id_autor else id_autor
        if novo_dono is not None:
            client.table("processos").update({
                "dono_da_vez": novo_dono,
                "prazo_dono_vez_inicio": _agora_cuiaba().isoformat(),
            }).eq("id", processo_id).execute()
    return MULTA_DECURSO_PRAZO


def _nivel_por_xp(xp_total: int) -> int:
    """0=Junior, 1=Pleno, ... baseado em 500 XP por nível."""
    if xp_total < 0:
        xp_total = 0
    return int(xp_total // XP_POR_NIVEL)


def _cargo_por_nivel(nivel: int) -> str:
    if nivel < 0:
        nivel = 0
    if nivel >= len(NIVEIS_CARGO):
        return NIVEIS_CARGO[-1]
    return NIVEIS_CARGO[nivel]


def _limite_processos_por_nivel(nivel: int) -> int:
    if nivel < 0:
        nivel = 0
    if nivel >= len(LIMITE_PROCESSOS_POR_NIVEL):
        return LIMITE_PROCESSOS_POR_NIVEL[-1]
    return LIMITE_PROCESSOS_POR_NIVEL[nivel]


def adicionar_xp(id_jogador: int, xp: int, client: Any) -> int:
    """Soma XP ao perfil e retorna o novo total."""
    resp = client.table("perfis").select("xp_total").eq(ID_COLUNA_JOGADOR, id_jogador).execute()
    atual = int(resp.data[0].get("xp_total") or 0) if resp.data else 0
    novo = atual + int(xp)
    client.table("perfis").update({"xp_total": novo}).eq(ID_COLUNA_JOGADOR, id_jogador).execute()
    return novo


def aplicar_level_up_se_preciso(id_jogador: int, client: Any) -> Optional[Dict[str, Any]]:
    """
    Level Up: a cada 500 XP, atualiza cargo (Junior->Pleno->...) e,
    se existir a coluna, atualiza limite de processos simultâneos.
    """
    resp = client.table("perfis").select("xp_total, cargo").eq(ID_COLUNA_JOGADOR, id_jogador).execute()
    if not resp.data:
        return None
    xp_total = int(resp.data[0].get("xp_total") or 0)
    nivel = _nivel_por_xp(xp_total)
    cargo_novo = _cargo_por_nivel(nivel)
    limite = _limite_processos_por_nivel(nivel)
    updates: Dict[str, Any] = {"cargo": cargo_novo}
    try:
        updates["limite_processos_simultaneos"] = limite
    except Exception:
        pass
    try:
        client.table("perfis").update(updates).eq(ID_COLUNA_JOGADOR, id_jogador).execute()
    except Exception:
        # se a coluna limite_processos_simultaneos não existir, atualiza só cargo
        client.table("perfis").update({"cargo": cargo_novo}).eq(ID_COLUNA_JOGADOR, id_jogador).execute()
    return {"xp_total": xp_total, "nivel": nivel, "cargo": cargo_novo, "limite_processos": limite}


def conceder_xp_por_peticao_fundamentada(
    processo_id: str,
    id_jogador: int,
    client: Any,
) -> Optional[Dict[str, Any]]:
    """
    Multiplicador de XP: cada petição protocolada com fundamento legal (CPC/CPP) gera 50 XP.
    Critério: processo.fundamentos_confirmados=True e fundamento_ultimo_artigo contém CPC/CPP.
    Aplica no máximo 1x por processo (xp_peticao_fundamentada_aplicado).
    """
    resp = client.table("processos").select("fundamentos_confirmados, fundamento_ultimo_artigo, xp_peticao_fundamentada_aplicado").eq("id", processo_id).execute()
    if not resp.data:
        return None
    proc = resp.data[0]
    if proc.get("xp_peticao_fundamentada_aplicado"):
        return None
    if not proc.get("fundamentos_confirmados"):
        return None
    art = str(proc.get("fundamento_ultimo_artigo") or "")
    if ("CPC" not in art.upper()) and ("CPP" not in art.upper()):
        return None
    novo_xp = adicionar_xp(id_jogador, XP_PETICAO_FUNDAMENTADA, client)
    try:
        client.table("processos").update({"xp_peticao_fundamentada_aplicado": True}).eq("id", processo_id).execute()
    except Exception:
        pass
    lvl = aplicar_level_up_se_preciso(id_jogador, client)
    return {"xp_ganho": XP_PETICAO_FUNDAMENTADA, "xp_total_novo": novo_xp, "level_up": lvl}


def _tabela_movimentacoes(client: Any) -> str:
    """
    Usa `movimentacoes` se existir; caso contrário, usa `andamentos`.
    Como não temos introspecção fácil, tentamos movimentacoes e caímos em andamentos se der erro.
    """
    try:
        client.table("movimentacoes").select("id").limit(1).execute()
        return "movimentacoes"
    except Exception:
        return "andamentos"


def registrar_movimentacao(
    processo_id: str,
    evento: str,
    responsavel: str,
    status_atual: Optional[str] = None,
) -> None:
    """
    Insere uma linha na timeline:
    - data_hora (Cuiabá)
    - movimentacao (evento)
    - responsavel
    - status_atual (opcional)
    """
    client = get_supabase_client()
    tabela = _tabela_movimentacoes(client)
    payload: Dict[str, Any] = {
        "processo_id": processo_id,
        "data_hora": _agora_cuiaba().isoformat(),
        "movimentacao": evento,
        "responsavel": responsavel,
    }
    if status_atual is not None:
        payload["status_atual"] = status_atual
    try:
        client.table(tabela).insert(payload).execute()
    except Exception:
        # Tabela pode não ter coluna status_atual (ex.: andamentos só tem processo_id, data_hora, movimentacao, responsavel)
        payload_pop = {k: v for k, v in payload.items() if k != "status_atual"}
        client.table(tabela).insert(payload_pop).execute()


def atualizar_status_processo(
    processo_id: str,
    novo_status: str,
    evento: str,
    responsavel: str,
) -> None:
    """
    Atualiza o status do processo e registra movimentação correspondente.
    """
    client = get_supabase_client()
    client.table("processos").update({"status": novo_status}).eq("id", processo_id).execute()
    registrar_movimentacao(
        processo_id=processo_id,
        evento=evento,
        responsavel=responsavel,
        status_atual=novo_status,
    )


def calcular_prazo_24h(inicio_iso: str) -> datetime:
    """
    Calcula o prazo de 24h a partir de um timestamp ISO (considerando fuso de Cuiabá).
    """
    dt = datetime.fromisoformat(inicio_iso.replace("Z", "+00:00"))
    # Converte aproximado para fuso de Cuiabá, depois soma 24h
    dt_cuiaba = dt.astimezone(timezone(timedelta(hours=-4)))
    return dt_cuiaba + timedelta(hours=24)


def aplicar_bonus_celeridade(
    id_jogador: int,
    valor_base: float,
    inicio_iso: str,
    fim_iso: Optional[str] = None,
) -> Optional[float]:
    """
    Se a tarefa foi concluída antes de 24h, adiciona Bônus de Celeridade (+10%).
    - valor_base: honorários base do jogador (por ex. 70% da sucumbência)
    - inicio_iso: quando a tarefa foi atribuída (ISO 8601)
    - fim_iso: quando foi concluída; se None, usa agora (Cuiabá)

    Retorna o valor do bônus aplicado (ou None se não aplicou).
    """
    fim = (
        datetime.fromisoformat(fim_iso.replace("Z", "+00:00"))
        if fim_iso
        else _agora_cuiaba()
    )
    prazo_24 = calcular_prazo_24h(inicio_iso)
    if fim <= prazo_24:
        bonus = round(valor_base * BONUS_CELERIDADE_PERCENT, 2)
        client = get_supabase_client()
        atualizar_honorarios(id_jogador, bonus, client)
        return bonus
    return None


# Faixas de honorários por rito ao confirmar sentença (moedas)
HONORARIOS_CIVEL_MIN, HONORARIOS_CIVEL_MAX = 2000.0, 5000.0
HONORARIOS_CRIME_MIN, HONORARIOS_CRIME_MAX = 3500.0, 8000.0

# Recurso Inominado (Art. 42 Lei 9.099/95)
PRAZO_RECURSO_DIAS = 10
PREPARO_RECURSAL = 500.0
XP_RECURSO_FUNDAMENTADO = 150
ESTADO_RECURSO_INTERPOSTO = "RECURSO_INTERPOSTO"
# Gatilho de Arquivamento: 72h (3 dias) após a sentença sem recurso → certidão automática
PRAZO_72H_ARQUIVAMENTO = 72


def _calcular_honorarios_sentenca(rito: str) -> float:
    """Cível: 2k–5k; Crime: 3.5k–8k (moedas)."""
    rito = (rito or RITO_CIVEL).upper().strip()
    if rito == RITO_CRIMINAL or rito == RITO_JECRIM:
        return round(random.uniform(HONORARIOS_CRIME_MIN, HONORARIOS_CRIME_MAX), 2)
    return round(random.uniform(HONORARIOS_CIVEL_MIN, HONORARIOS_CIVEL_MAX), 2)


def protocolar_sentenca_final(
    processo_id: str,
    id_vencedor: int,
    rito: str,
    responsavel: str = "Magistrado",
    client: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Lógica de finalização: ao confirmar a sentença, encerra o ciclo de jogo.
    - Cálculo de vitória: transfere honorários (Cível 2k–5k / Crime 3.5k–8k) para o saldo do vencedor.
    - Ações Concluídas: só somam +1 na Certidão de Trânsito ou no Termo de Acordo (validação de bagagem).
    - Registra movimentação e aplica gc.collect() (padrão LGPD).
    """
    if client is None:
        client = get_supabase_client()
    honorarios = _calcular_honorarios_sentenca(rito)
    if id_vencedor and id_vencedor > 0:
        atualizar_honorarios(id_vencedor, honorarios, client)
    sentenca_em = _agora_cuiaba().isoformat()
    update_proc: Dict[str, Any] = {
        "status": ESTADO_TRANSITADO_JULGADO,
        "venceu": True,
        "sentenca_em": sentenca_em,
        "honorarios_sentenca": honorarios,
        "id_vencedor_sentenca": id_vencedor,
    }
    try:
        client.table("processos").update(update_proc).eq("id", processo_id).execute()
    except Exception:
        client.table("processos").update({
            "status": ESTADO_TRANSITADO_JULGADO,
            "venceu": True,
        }).eq("id", processo_id).execute()
    registrar_movimentacao(
        processo_id,
        f"SENTENÇA PROFERIDA - TRANSITADO EM JULGADO. Honorários de {honorarios:.0f} moedas creditados ao vencedor (ID {id_vencedor}).",
        responsavel,
        status_atual=ESTADO_TRANSITADO_JULGADO,
    )

    # Recompensa de mérito: se o vencedor for o Autor, devolve o XP de entrada + bônus de 50 XP
    try:
        resp_proc = (
            client.table("processos")
            .select("id_autor, xp_custo_entrada")
            .eq("id", processo_id)
            .limit(1)
            .execute()
        )
        if resp_proc.data:
            proc = resp_proc.data[0]
            id_autor = proc.get("id_autor")
            custo_xp = float(proc.get("xp_custo_entrada") or 0)
            if id_autor and int(id_autor) == int(id_vencedor) and custo_xp > 0:
                bonus_total = int(custo_xp) + XP_BONUS_MERITO_AUTOR
                novo_xp = adicionar_xp(int(id_autor), bonus_total, client)
                registrar_movimentacao(
                    processo_id,
                    f"RECOMPENSA DE MÉRITO: devolução de {int(custo_xp)} XP de entrada + {XP_BONUS_MERITO_AUTOR} XP de bônus ao Autor (XP total: {novo_xp}).",
                    "Sistema",
                    status_atual=ESTADO_TRANSITADO_JULGADO,
                )
    except Exception:
        pass

    gc.collect()
    return {
        "honorarios": honorarios,
        "id_vencedor": id_vencedor,
        "processo_concluido": True,
    }


def sentenciar_procedente(
    processo_id: str,
    id_vencedor: int,
    valor_causa: float,
    responsavel: str = "Juiz (IA)",
) -> Dict[str, Any]:
    """
    Aplica a sentença procedente:
    - Calcula sucumbência 70/15/15
    - Credita 70% ao vencedor
    - Atualiza status para CONCLUSO_SENTENCA e depois TRANSITADO_JULGADO (se desejar)
    - Registra movimentação "SENTENÇA PROFERIDA - JULGADO PROCEDENTE"
    """
    client = get_supabase_client()
    suc = calcular_sucumbencia(valor_causa)
    # Se réu reincidente, duplicar penas em moedas (efeito pedagógico no jogo)
    try:
        resp = (
            client.table("perfis")
            .select("reu_reincidente")
            .eq(ID_COLUNA_JOGADOR, id_vencedor)
            .limit(1)
            .execute()
        )
        if resp.data and bool(resp.data[0].get("reu_reincidente")):
            suc["advogado"] *= 2
    except Exception:
        pass
    novo_saldo = atualizar_honorarios(id_vencedor, suc["advogado"], client)

    # Atualiza status para CONCLUSO_SENTENCA e grava andamento
    atualizar_status_processo(
        processo_id,
        ESTADO_CONCLUSO_SENTENCA,
        "SENTENÇA PROFERIDA - JULGADO PROCEDENTE",
        responsavel,
    )

    return {
        "sucumbencia": suc,
        "novo_saldo_vencedor": novo_saldo,
    }


def intimar_reu_apos_peticao(
    processo_id: str,
    id_autor: int,
    inicio_iso: Optional[str] = None,
    fim_iso: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Protocolo e Transição após Petição Inicial:
    - Muda status para CONTESTACAO (AGUARDANDO_CONTESTACAO / PRAZO PARA O RÉU)
    - Registra movimentação: "PETIÇÃO INICIAL PROTOCOLADA - ADV: ELZIO"
    - Registra movimentação: "EXPEDIDA INTIMAÇÃO PARA CONTESTAÇÃO"
    - Passa o dono_da_vez para o Réu (id_reu)
    - Aplica (opcionalmente) bônus de celeridade se concluir antes do prazo
    - Analisa risco: se tem Carta Armadilha, o Réu poderá arguir falsidade no próximo turno
    """
    client = get_supabase_client()
    # Carrega processo atual
    resp = client.table("processos").select("*").eq("id", processo_id).execute()
    if not resp.data:
        raise RuntimeError("Processo não encontrado para intimação.")
    proc = resp.data[0]

    # Atualiza status e registra Petição Inicial protocolada
    novo_status = ESTADO_CONTESTACAO
    atualizar_status_processo(
        processo_id,
        novo_status,
        "PETIÇÃO INICIAL PROTOCOLADA - ADV: ELZIO",
        f"Advogado (ID {id_autor})",
    )

    # Selo de intimação para contestação
    registrar_movimentacao(
        processo_id=processo_id,
        evento="EXPEDIDA INTIMAÇÃO PARA CONTESTAÇÃO",
        responsavel="Sistema",
        status_atual=novo_status,
    )

    # Passagem do bastão: dono_da_vez = Réu
    id_reu = proc.get("id_reu")
    if id_reu is not None:
        client.table("processos").update({"dono_da_vez": id_reu}).eq("id", processo_id).execute()

    # Bônus de Celeridade (se tivermos timestamp de início)
    bonus = None
    if inicio_iso:
        # valor base: 70% da sucumbência de um eventual valor_causa
        valor_causa = float(proc.get("valor_causa", 0) or 0)
        if valor_causa > 0:
            suc = calcular_sucumbencia(valor_causa)
            base = suc["advogado"]
            bonus = aplicar_bonus_celeridade(id_autor, base, inicio_iso, fim_iso=fim_iso)

    # Análise de risco: se tem Carta Armadilha, Réu poderá arguir falsidade
    tem_armadilha = bool(proc.get("tem_carta_armadilha"))

    # XP por petição fundamentada (se o jogador confirmou fundamento CPC/CPP)
    xp_info = None
    try:
        xp_info = conceder_xp_por_peticao_fundamentada(processo_id, id_autor, client)
        if xp_info:
            registrar_movimentacao(
                processo_id=processo_id,
                evento=f"BONIFICAÇÃO: PETIÇÃO FUNDAMENTADA (CPC/CPP) +{xp_info['xp_ganho']} XP",
                responsavel="Sistema",
                status_atual=novo_status,
            )
    except Exception:
        xp_info = None

    return {
        "processo_id": processo_id,
        "novo_status": novo_status,
        "dono_da_vez": id_reu,
        "bonus_celeridade": bonus,
        "tem_carta_armadilha": tem_armadilha,
        "xp_peticao_fundamentada": xp_info,
    }


def protocolar_contestacao(
    processo_id: str,
    id_reu: int,
    responsavel: str = "Réu",
    client: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Protocola a contestação do réu e avança para a fase decisória (concluso para sentença).
    - Exige que o processo esteja em CONTESTACAO (prazo para o réu).
    - Atualiza status para CONCLUSO_SENTENCA.
    - Registra movimentação "CONTESTAÇÃO PROTOCOLADA".
    - Passa dono_da_vez para o réu (para poder proferir sentença em seguida no single-player).
    """
    if client is None:
        client = get_supabase_client()
    resp = client.table("processos").select("*").eq("id", processo_id).execute()
    if not resp.data:
        raise RuntimeError("Processo não encontrado para protocolo de contestação.")
    proc = resp.data[0]
    status_atual = (proc.get("status") or "").upper()
    if ESTADO_CONTESTACAO not in status_atual and "CONTESTA" not in status_atual:
        raise RuntimeError(
            f"Processo não está aguardando contestação (status atual: {status_atual})."
        )

    atualizar_status_processo(
        processo_id,
        ESTADO_CONCLUSO_SENTENCA,
        "CONTESTAÇÃO PROTOCOLADA - CONCLUSO PARA SENTENÇA",
        responsavel,
    )

    # Passa a vez para o réu (no single-player ele pode em seguida proferir sentença)
    client.table("processos").update({"dono_da_vez": id_reu}).eq("id", processo_id).execute()

    return {
        "processo_id": processo_id,
        "novo_status": ESTADO_CONCLUSO_SENTENCA,
        "dono_da_vez": id_reu,
    }


def imprimir_arvore_movimentacoes(processo_id: str) -> None:
    """
    Exibe no terminal uma árvore vertical de movimentações no estilo PJe:
    Ordem | Evento (Movimentação) | Ator (Responsável) | Status Atual
    """
    client = get_supabase_client()
    tabela = _tabela_movimentacoes(client)
    resp = (
        client.table(tabela)
        .select("*")
        .eq("processo_id", processo_id)
        .order("data_hora")
        .execute()
    )
    movs: List[Dict[str, Any]] = resp.data or []

    print("=" * 70)
    print("ÁRVORE DE MOVIMENTAÇÕES - PJe")
    print("=" * 70)
    print(f"{'#':<3} {'Evento':<40} {'Ator':<18} {'Status Atual'}")
    print("-" * 70)
    for idx, m in enumerate(movs, 1):
        evento = (m.get("movimentacao") or m.get("andamento") or "").strip()
        ator = (m.get("responsavel") or "").strip()
        status_atual = (m.get("status_atual") or "").strip()
        print(f"{idx:<3} {evento[:38]:<40} {ator[:16]:<18} {status_atual}")
    print("=" * 70)


# --- Protocolo LGPD (DSI Standard) ---
# Dados fictícios de Cuiabá para anonimização (Art. 5º LGPD)
LGPD_PLACEHOLDER_CPF = "000.000.000-00"
LGPD_PLACEHOLDER_NOME = "Cidadão Anonimizado"
LGPD_PLACEHOLDER_ENDERECO = "Bairro Pedra 90, Cuiabá/MT"
LGPD_PLACEHOLDER_EMAIL = "anonimo@exemplo.mt.gov.br"

def _anonimizar_texto_lgpd(texto: str) -> str:
    """
    Anonimiza CPFs (XXX.XXX.XXX-XX), nomes próprios comuns e endereços
    por dados fictícios de Cuiabá. Destruir o texto original após uso (del + gc.collect).
    """
    if not texto or not isinstance(texto, str):
        return texto
    out = texto
    # CPF: 000.000.000-00 ou 00000000000
    out = re.sub(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}", LGPD_PLACEHOLDER_CPF, out)
    # Endereços comuns (simplificado)
    out = re.sub(
        r"(Rua|Av\.|Avenida|Bairro)\s+[^,]+(,\s*Cuiabá)?",
        LGPD_PLACEHOLDER_ENDERECO,
        out,
        flags=re.IGNORECASE,
    )
    # Nomes (lista mínima para não remover termos jurídicos)
    for termo in ("Nome do autor", "Nome do réu", "Reclamante", "Reclamado"):
        if termo.lower() in out.lower():
            out = re.sub(r"(?i)" + re.escape(termo) + r"\s*:?\s*[^\n\r,;]+", termo + ": " + LGPD_PLACEHOLDER_NOME, out)
    return out


def processar_upload_lgpd(
    conteudo_raw: bytes,
    nome_arquivo: str,
    processo_id: str,
    id_jogador: int,
) -> Tuple[bytes, int]:
    """
    Protocolo LGPD (DSI Standard): processa upload via io.BytesIO, anonimiza
    CPFs/nomes/endereços por dados fictícios de Cuiabá, destrói o dado real da RAM
    (del + gc.collect). Retorna (conteudo_anonimo, tamanho).
    """
    buffer = io.BytesIO(conteudo_raw)
    try:
        raw_text = buffer.read().decode("utf-8", errors="replace")
    except Exception:
        raw_text = conteudo_raw.decode("latin-1", errors="replace")
    anon = _anonimizar_texto_lgpd(raw_text)
    resultado = anon.encode("utf-8")
    tamanho = len(resultado)
    del raw_text, anon
    buffer.close()
    del buffer, conteudo_raw
    gc.collect()
    return resultado, tamanho


def verificar_promocao_advogado(id_jogador: int, client: Any) -> bool:
    """
    Promoção para Advogado exige 1.000 XP e 10 ações concluídas.
    Retorna True se o perfil atende e ainda não é Advogado.
    """
    resp = client.table("perfis").select("xp_total, acoes_concluidas, cargo").eq(ID_COLUNA_JOGADOR, id_jogador).execute()
    if not resp.data:
        return False
    row = resp.data[0]
    xp = int(row.get("xp_total") or 0)
    acoes = int(row.get("acoes_concluidas") or 0)
    cargo = (row.get("cargo") or "").strip()
    if cargo == "Advogado":
        return False
    return xp >= XP_PROMOCAO_ADVOGADO and acoes >= ACOES_PROMOCAO_ADVOGADO


def aplicar_penalidade_abandono(id_jogador: int, client: Any) -> None:
    """Penaliza abandono de processos: subtrai uma participação (acoes_concluidas - 1, mínimo 0)."""
    resp = client.table("perfis").select("acoes_concluidas").eq(ID_COLUNA_JOGADOR, id_jogador).execute()
    if not resp.data:
        return
    atual = max(0, int(resp.data[0].get("acoes_concluidas") or 0) - 1)
    client.table("perfis").update({"acoes_concluidas": atual}).eq(ID_COLUNA_JOGADOR, id_jogador).execute()


def bonus_xp_selo_mestre_conciliacao(acordos_consecutivos: int) -> float:
    """Retorna multiplicador de XP (1.2) se fechou 5 acordos seguidos (Art. 74/76)."""
    if acordos_consecutivos >= ACORDOS_PARA_SELO_MESTRE:
        return BONUS_SELO_MESTRE_CONCILIACAO
    return 1.0


def get_kpis_auditoria(id_jogador: int, client: Any) -> Dict[str, Any]:
    """
    Dashboard de Auditoria (acesso exclusivo ID 6224).
    KPIs: contador LGPD, taxa de conciliação, histórico de limpeza de RAM.
    """
    if id_jogador != ID_AUDITORIA:
        return {"acesso": "negado", "motivo": "Acesso exclusivo para ID 6224"}
    # Contagem de processos com anonimização LGPD (usamos metadado se existir; senão estimativa)
    resp_proc = client.table("processos").select("id, status").execute()
    processos = resp_proc.data or []
    total_processos = len(processos)
    encerrados_acordo = sum(1 for p in processos if (p.get("status") or "").upper() == ESTADO_ENCERRADO_ACORDO)
    taxa_conciliacao = (encerrados_acordo / total_processos * 100) if total_processos else 0
    # lgpd_uploads e ram_cleanups podem ser colunas em uma tabela auditoria; aqui retorno placeholder
    return {
        "acesso": "ok",
        "id_auditoria": ID_AUDITORIA,
        "total_processos": total_processos,
        "encerrados_por_acordo": encerrados_acordo,
        "taxa_conciliacao_percent": round(taxa_conciliacao, 2),
        "contador_lgpd_uploads": getattr(get_kpis_auditoria, "_lgpd_count", 0),
        "historico_limpeza_ram": getattr(get_kpis_auditoria, "_ram_cleanups", 0),
    }


if __name__ == "__main__":
    # Exemplo rápido (ajuste o processo_id para testar):
    print("PJe Engine carregado. Use as funções deste módulo a partir de outros scripts.")

