"""Controle CNPJ para o app web: o que cada aba mostra, em JSON.

Os montadores não desenham nada e não gravam nada. As contas moram em
``core.pj`` e ``core.previstos`` (a view do Streamlit chama as mesmas); aqui só
se junta o resultado, se decide o tom de cada número (``positivo``, ``alerta``,
``negativo`` ou ``info``) e se copia o texto que a view mostra.

Regras do contrato:
- número vai cru e data vai em ISO; formatar é com o front;
- dado sem fonte é ``None``, nunca zero;
- fonte secundária que falha vira uma linha em ``avisos`` e a tela segue;
- falha da fonte base (empresa, lançamentos, plano de contas) levanta
  ``TelaIndisponivel`` (503), sem o detalhe do erro.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from api.comum import TelaIndisponivel, ler_fonte
from core.pj import relatorios as rel
from core.pj import repositorio as repo
from core.pj.painel import (
    conferencia_saldo,
    datas_do_balanco,
    estimativa_do_mes,
    periodos_da_escolha,
    periodos_disponiveis,
    periodos_do_ano_ate,
    previstos_de,
    rotulo_mes,
)
from core.pj.plano_contas import NOME_GRUPO, PlanoDeContas
from core.previstos import projetar_saldo, resumir, situacao
from core.utils import fmt_moeda

_log = logging.getLogger("api")

PERIODOS_DRE = {"mes": "Mês", "ano": "Ano", "12m": "Últimos 12 meses"}
#: Código que o front manda para "sem categoria" no filtro de lançamentos.
SEM_CATEGORIA_CODIGO = "-"
MAX_DIAS_PROJECAO = 90

NOTA_SEM_CATEGORIA = ("Movimento sem categoria entra no caixa e no saldo, mas fica fora da DRE "
                      "até ser classificado na aba Lançamentos.")
NOTA_FORA_DO_RESULTADO = ("Mexem no caixa, não no lucro: aporte, distribuição de lucros, "
                          "transferência, empréstimo e aplicação.")
NOTA_BALANCO = ("Balanço gerencial, montado com o que o app tem: o caixa conferido com o banco, "
                "as contas a pagar e a receber e as categorias de empréstimo, aplicação, aporte e "
                "distribuição. Imobilizado, estoque, tributo a recolher e o que nunca passou pela "
                "conta não aparecem; o balanço oficial é o do contador.")
NOTA_BALANCO_DATA_PASSADA = ("Em data passada, contas a pagar e a receber ficam de fora: o app "
                             "não sabe o que estava em aberto naquele dia.")
NOTA_EMPRESTIMO_NEGATIVO = ("Empréstimos negativos: há pagamento de empréstimo tomado antes do "
                            "primeiro extrato, que o app não viu entrar.")
NOTA_BALANCO_SEM_CATEGORIA = ("Movimentos sem categoria entram no caixa, mas o app não sabe de "
                              "que lado pô-los; classifique-os na aba Lançamentos.")
MENSAGEM_SEM_SALDO_DE_ABERTURA = ("Sem saldo de abertura não há caixa, e sem caixa não há "
                                  "balanço. Importe um extrato com saldo em Configurações › "
                                  "Atualização de dados › 🏢 CNPJ.")
MENSAGEM_SEM_LANCAMENTOS = ("Nenhum lançamento da empresa ainda. Importe o extrato em "
                            "Configurações › Atualização de dados › 🏢 CNPJ, ou crie um "
                            "lançamento manual na aba Lançamentos.")
NOTA_ESTIMATIVA = ("Estimativa. O valor oficial é o do PGDAS-D, que trata atividades mistas, ISS "
                   "retido, segregação de receitas e o início de atividade com regra própria. A "
                   "receita considerada é a Receita bruta menos as devoluções a clientes, no mês "
                   "em que o dinheiro passou pela conta.")


# ─────────────────────────────────────────────────────────────────────────────
# Peças comuns
# ─────────────────────────────────────────────────────────────────────────────

def _fonte_base() -> tuple[dict | None, list[dict], PlanoDeContas]:
    try:
        return repo.obter_empresa(), repo.listar_lancamentos(), repo.plano_de_contas()
    except Exception as exc:  # noqa: BLE001
        _log.warning("Controle CNPJ: fonte base indisponível", exc_info=True)
        raise TelaIndisponivel("Não foi possível ler o financeiro da empresa.") from exc


def _cnpj_formatado(cnpj: str | None) -> str | None:
    if not cnpj:
        return None
    if len(cnpj) != 14:
        return cnpj
    return f"{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}"


def _anexo(empresa: dict | None) -> str:
    return (empresa or {}).get("anexo_simples") or repo.ANEXO_PADRAO


def _iso(d: Any) -> str | None:
    return d.isoformat() if hasattr(d, "isoformat") else None


def _data_br(d: Any) -> str:
    return d.strftime("%d/%m/%Y") if hasattr(d, "strftime") else "-"


def _pct(valor: float, casas: int = 1) -> str:
    return f"{valor:.{casas}%}".replace(".", ",")


def _tom_sinal(valor: float | None) -> str | None:
    if valor is None:
        return None
    return "positivo" if valor >= 0 else "negativo"


# ─────────────────────────────────────────────────────────────────────────────
# /base
# ─────────────────────────────────────────────────────────────────────────────

def montar_base(hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    empresa, lancs, _plano = _fonte_base()
    dados = None
    if empresa:
        dados = {"razao_social": empresa.get("razao_social"), "cnpj": empresa.get("cnpj"),
                 "cnpj_formatado": _cnpj_formatado(empresa.get("cnpj")),
                 "anexo_simples": _anexo(empresa)}
    return {
        "empresa": dados,
        "n_lancamentos": len(lancs),
        "periodos": [{"ano": a, "mes": m, "rotulo": rotulo_mes(a, m)}
                     for a, m in periodos_disponiveis(lancs, hoje)],
        "mensagem_sem_lancamentos": None if lancs else MENSAGEM_SEM_LANCAMENTOS,
        "avisos": [],
    }


# ─────────────────────────────────────────────────────────────────────────────
# /visao-geral
# ─────────────────────────────────────────────────────────────────────────────

def _conferencia(conf: dict | None) -> dict | None:
    if conf is None:
        return None
    if conf["fecha"]:
        tom = "positivo"
        texto = (f"Conferência: o saldo do app fecha com o do banco em {_data_br(conf['data'])} "
                 f"({fmt_moeda(conf['saldo_banco'])}).")
    else:
        tom = "alerta"
        texto = (f"Conferência: em {_data_br(conf['data'])} o banco tinha "
                 f"{fmt_moeda(conf['saldo_banco'])} e o app calcula {fmt_moeda(conf['saldo_app'])} "
                 f"— diferença de {fmt_moeda(conf['diferenca'])}. Falta ou sobra lançamento até "
                 "essa data.")
    return {"tom": tom, "texto": texto, "data": _iso(conf["data"]),
            "saldo_banco": conf["saldo_banco"], "saldo_app": conf["saldo_app"],
            "diferenca": conf["diferenca"]}


def montar_visao_geral(hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    empresa, lancs, _plano = _fonte_base()
    avisos: list[str] = []
    ano = hoje.year
    d = rel.dre(lancs, periodos_do_ano_ate(hoje))
    periodo = (f"{rotulo_mes(ano, 1)[:3]}–{rotulo_mes(ano, hoje.month)}" if hoje.month > 1
               else rotulo_mes(ano, 1))
    saldo = repo.saldo_calculado(empresa, lancs, hoje)
    saldos_extrato = ler_fonte("saldos do extrato", repo.listar_saldos_extrato, [], avisos)
    conf = conferencia_saldo(saldos_extrato, empresa, lancs)
    sem_n = d["sem_categoria_n"]
    return {
        "periodo_rotulo": periodo,
        "kpis": {
            "receita_bruta_ano": d["grupos"]["receita_bruta"],
            "resultado_ano": d["resultado"],
            "margem": d["margem"],
            "saldo": saldo,
            "sem_categoria_n": sem_n,
            "sem_categoria_total": d["sem_categoria_total"],
        },
        "kpis_tom": {"resultado_ano": _tom_sinal(d["resultado"]),
                     "sem_categoria": "negativo" if sem_n else None},
        "nota_sem_categoria": NOTA_SEM_CATEGORIA if sem_n else None,
        "serie": [{"ano": s["ano"], "mes": s["mes"], "rotulo": rotulo_mes(s["ano"], s["mes"]),
                   "entradas": s["entradas"], "saidas": s["saidas"], "resultado": s["resultado"]}
                  for s in rel.serie_mensal(lancs, date(ano, hoje.month, 1))],
        "conferencia": _conferencia(conf),
        "avisos": avisos,
    }


# ─────────────────────────────────────────────────────────────────────────────
# /lancamentos
# ─────────────────────────────────────────────────────────────────────────────

def _origem(x: dict) -> str:
    if x["origem"] == "extrato":
        return "extrato"
    return "manual · conciliado" if x["chave"] else "manual"


def montar_lancamentos(ano: int | None, mes: int | None, categorias: list[str] | None,
                       busca: str, hoje: date | None = None) -> dict:
    if (ano is None) != (mes is None):
        raise ValueError("Informe ano e mês juntos, ou nenhum dos dois.")
    _empresa, lancs, plano = _fonte_base()
    if ano is None:
        do_periodo, vazio = list(lancs), "Nenhum lançamento registrado ainda."
    else:
        do_periodo = [x for x in lancs if x["data"].year == ano and x["data"].month == mes]
        vazio = f"Nenhum lançamento em {rotulo_mes(ano, mes)}."

    busca = busca or ""
    # Como a view: código que não existe mais no plano é descartado; "-" é sem categoria.
    codigos = [None if c == SEM_CATEGORIA_CODIGO else c for c in (categorias or [])
               if c == SEM_CATEGORIA_CODIGO or c in plano.por_codigo]
    filtrando = bool(codigos) or bool(busca.strip())
    visiveis = rel.filtrar_lancamentos(do_periodo, codigos, busca) if do_periodo else []

    resumo = None
    if do_periodo and filtrando:
        resumo = {"mostrados": len(visiveis), "total": len(do_periodo),
                  "entradas": round(sum(x["valor"] for x in visiveis if x["valor"] > 0), 2),
                  "saidas": round(sum(x["valor"] for x in visiveis if x["valor"] < 0), 2)}
    mensagem = None
    if not do_periodo:
        mensagem = vazio
    elif not visiveis:
        mensagem = "Nenhum lançamento do período passa nos filtros."

    return {
        "linhas": [{"id": x["id"], "data": _iso(x["data"]), "descricao": x["descricao"],
                    "categoria_rotulo": plano.rotulo(x["categoria"]),
                    "categoria": x["categoria"] or None, "valor": x["valor"],
                    "situacao": "previsto" if x["status"] == "previsto" else "pago",
                    "origem": _origem(x)}
                   for x in sorted(visiveis, key=lambda x: x["data"], reverse=True)],
        "resumo_filtro": resumo,
        "mensagem_vazio": mensagem,
        "pendentes_n": sum(1 for x in do_periodo if not x["categoria"]),
        # Como a view: "Classificar" lista os sem categoria do PERÍODO (não só os filtrados), até 40.
        "pendentes": [{"id": x["id"], "data": _iso(x["data"]), "descricao": x["descricao"],
                       "valor": x["valor"]}
                      for x in do_periodo if not x["categoria"]][:rel.MAX_PENDENTES],
        "categorias_opcoes": [{"codigo": SEM_CATEGORIA_CODIGO, "nome": "Sem categoria"},
                              *[{"codigo": c.codigo, "nome": c.nome} for c in plano.todas]],
        "avisos": [],
    }


# ─────────────────────────────────────────────────────────────────────────────
# /previstos
# ─────────────────────────────────────────────────────────────────────────────

def montar_previstos(hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    empresa, lancs, plano = _fonte_base()
    previstos = previstos_de(lancs, plano)
    r = resumir(previstos, hoje)
    saldo = repo.saldo_calculado(empresa, lancs, hoje)
    projecao = (projetar_saldo(saldo, previstos, hoje, hoje + timedelta(days=MAX_DIAS_PROJECAO))
                if saldo is not None else [])
    final = projecao[-1]["saldo_apos"] if projecao else saldo
    fonte = projecao or sorted(previstos, key=lambda p: p["vencimento"])
    linhas = []
    for p in fonte:
        sit = situacao(p["vencimento"], hoje)
        serie = f" ({p['parcela']}/{p['total_parcelas']})" if p["total_parcelas"] > 1 else ""
        linhas.append({"id": p["id"], "vencimento": _iso(p["vencimento"]),
                       "descricao": p["descricao"] + serie, "categoria_rotulo": p["categoria"],
                       "valor": p["valor"], "situacao": sit, "vencido": sit == "vencido",
                       "saldo_apos": p["saldo_apos"] if projecao else None})
    return {
        "vazio": not previstos,
        "mensagem_vazio": None if previstos else "Nenhuma conta a pagar ou a receber em aberto.",
        "tem_projecao": bool(projecao),
        "kpis": {"vencidos_n": r["n_vencidos"], "vencidos_total": r["total_vencido"],
                 "a_pagar_30d": r["a_pagar"], "a_receber_30d": r["a_receber"],
                 "saldo_hoje": saldo, "saldo_90d": final},
        "kpis_tom": {"vencidos": "negativo" if r["n_vencidos"] else None,
                     "saldo_90d": _tom_sinal(final)},
        "linhas": linhas,
        # "Dar baixa" lista TODOS os previstos em aberto, na ordem da view; a tabela acima para
        # nos 90 dias da projeção quando há saldo, e o previsto mais distante sumiria da escolha.
        "para_baixa": [{"id": p["id"], "vencimento": _iso(p["vencimento"]),
                        "descricao": p["descricao"], "valor": p["valor"]} for p in previstos],
        "data_padrao": hoje.isoformat(),
        "avisos": [],
    }


# ─────────────────────────────────────────────────────────────────────────────
# /dre
# ─────────────────────────────────────────────────────────────────────────────

def montar_dre(ano: int | None, mes: int | None, periodo: str, hoje: date | None = None) -> dict:
    if periodo not in PERIODOS_DRE:
        raise ValueError(f"Período inválido: {periodo}")
    hoje = hoje or date.today()
    _empresa, lancs, plano = _fonte_base()
    ano = hoje.year if ano is None else ano
    mes = hoje.month if mes is None else mes
    d = rel.dre(lancs, periodos_da_escolha(PERIODOS_DRE[periodo], ano, mes))
    g = d["grupos"]

    def categorias(grupo: str) -> list[dict]:
        return [{"chave": c.codigo, "rotulo": c.nome, "valor": d["categorias"][c.codigo],
                 "tipo": "categoria"}
                for c in plano.do_grupo(grupo) if d["categorias"].get(c.codigo)]

    def total(chave: str, rotulo: str, valor: float) -> dict:
        return {"chave": chave, "rotulo": rotulo, "valor": valor, "tipo": "total"}

    linhas = [
        total("receita_bruta", NOME_GRUPO["receita_bruta"], g["receita_bruta"]),
        *categorias("receita_bruta"),
        total("deducoes", "(−) " + NOME_GRUPO["deducoes"], g["deducoes"]),
        *categorias("deducoes"),
        total("receita_liquida", "= Receita líquida", d["receita_liquida"]),
        total("custos", "(−) " + NOME_GRUPO["custos"], g["custos"]),
        *categorias("custos"),
        total("lucro_bruto", "= Lucro bruto", d["lucro_bruto"]),
        total("despesas_operacionais", "(−) " + NOME_GRUPO["despesas_operacionais"],
              g["despesas_operacionais"]),
        *categorias("despesas_operacionais"),
        total("pessoal", "(−) " + NOME_GRUPO["pessoal"], g["pessoal"]),
        *categorias("pessoal"),
        total("resultado_operacional", "= Resultado operacional", d["resultado_operacional"]),
        total("financeiro", "(±) " + NOME_GRUPO["financeiro"], g["financeiro"]),
        *categorias("financeiro"),
        total("resultado", "= Resultado do período", d["resultado"]),
    ]
    fora = [{"rotulo": x["rotulo"], "valor": x["valor"]} for x in categorias("fora_do_resultado")]
    n_sem = d["sem_categoria_n"]
    return {
        "linhas": linhas,
        "fora_do_resultado": fora,
        "nota_fora_do_resultado": NOTA_FORA_DO_RESULTADO if fora else None,
        "margem": d["margem"],
        "nota_regime": None if d["margem"] is None else (
            f"Margem do período: {_pct(d['margem'])} da receita bruta. Regime de caixa: cada "
            "lançamento conta no mês em que o dinheiro passou pela conta."),
        "sem_categoria_n": n_sem,
        "sem_categoria_total": d["sem_categoria_total"],
        "aviso_sem_categoria": None if not n_sem else (
            f"{n_sem} lançamento(s) sem categoria somando {fmt_moeda(d['sem_categoria_total'])} "
            "ficaram fora desta DRE. Classifique na aba Lançamentos."),
        "avisos": [],
    }


# ─────────────────────────────────────────────────────────────────────────────
# /balanco
# ─────────────────────────────────────────────────────────────────────────────

def _itens(itens: list[tuple[str, float]]) -> list[dict]:
    """Linhas do balanço sem as zeradas, como a tela."""
    return [{"nome": nome, "valor": v} for nome, v in itens if v]


def montar_balanco(data: date | None = None, hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    empresa, lancs, _plano = _fonte_base()
    data = data or hoje
    datas = [{"valor": d.isoformat(), "rotulo": rotulo} for rotulo, d in datas_do_balanco(lancs, hoje)]
    b = rel.balanco(lancs, (empresa or {}).get("saldo_inicial"),
                    (empresa or {}).get("data_saldo_inicial"), data,
                    contas_em_aberto=data >= hoje)
    if b is None:
        return {"data": data.isoformat(), "datas": datas, "balanco": None, "balanco_tom": None,
                "notas": [MENSAGEM_SEM_SALDO_DE_ABERTURA], "avisos": []}

    notas = [NOTA_BALANCO]
    if not b["contas_em_aberto"]:
        notas.append(NOTA_BALANCO_DATA_PASSADA)
    if any(nome == "Empréstimos e financiamentos" and v < 0 for nome, v in b["passivo"]):
        notas.append(NOTA_EMPRESTIMO_NEGATIVO)
    if any(nome == "Movimentos sem categoria" and v for nome, v in b["patrimonio_liquido"]):
        notas.append(NOTA_BALANCO_SEM_CATEGORIA)
    return {
        "data": data.isoformat(),
        "datas": datas,
        "balanco": {
            "total_ativo": b["total_ativo"], "total_passivo": b["total_passivo"],
            "total_pl": b["total_pl"],
            "total_passivo_mais_pl": round(b["total_passivo"] + b["total_pl"], 2),
            "ativo": _itens(b["ativo"]), "passivo": _itens(b["passivo"]),
            "patrimonio_liquido": _itens(b["patrimonio_liquido"]),
            "contas_em_aberto": b["contas_em_aberto"],
        },
        "balanco_tom": _tom_sinal(b["total_pl"]),
        "notas": notas,
        "avisos": [],
    }


# ─────────────────────────────────────────────────────────────────────────────
# /impostos
# ─────────────────────────────────────────────────────────────────────────────

def montar_impostos(ano: int | None, mes: int | None, hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    empresa, lancs, _plano = _fonte_base()
    ano = hoje.year if ano is None else ano
    mes = hoje.month if mes is None else mes
    anexo = _anexo(empresa)
    calc = estimativa_do_mes(lancs, anexo, ano, mes)
    est, das_pago, seguinte = calc["estimativa"], calc["das_pago"], calc["seguinte"]
    # Sem DAS estimado não há diferença: dado ausente nunca vira número.
    dif = (round(das_pago - est.das_estimado, 2)
           if das_pago and est.das_estimado is not None else None)
    return {
        "periodo_rotulo": rotulo_mes(ano, mes),
        "kpis": {"receita_mes": est.receita_mes, "rbt12": est.rbt12,
                 "rbt12_proporcional": est.rbt12_proporcional,
                 # Mesmo texto e mesma condição do card RBT12 da view.
                 "rbt12_detalhe": ("proporcional (menos de 12 meses)" if est.rbt12_proporcional
                                   else "12 meses anteriores"),
                 "aliquota_efetiva": est.aliquota_efetiva, "anexo_aplicado": est.anexo_aplicado,
                 "faixa": est.faixa, "das_estimado": est.das_estimado,
                 "vencimento_rotulo": rotulo_mes(*seguinte)},
        "empresa_anexo": anexo,
        "aviso_estimativa": est.aviso or None,
        "fator_r": est.fator_r,
        "nota_fator_r": None if est.fator_r is None else (
            f"Fator R: {_pct(est.fator_r)} (folha de 12 meses ÷ RBT12). No Anexo V, de 28% "
            "para cima a tributação é pelo Anexo III."),
        "das_pago": das_pago or None,
        "das_diferenca": dif,
        "nota_das_pago": None if not das_pago else (
            f"DAS pago em {rotulo_mes(*seguinte)}: {fmt_moeda(das_pago)} "
            + ("(sem DAS estimado para comparar)." if dif is None else
               f"(estimado {fmt_moeda(est.das_estimado)}, diferença {fmt_moeda(dif)}).")),
        "nota_estimativa": NOTA_ESTIMATIVA,
        "avisos": [],
    }
