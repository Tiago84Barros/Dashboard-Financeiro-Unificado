"""Controle CNPJ: o que a tela monta antes de desenhar, sem Streamlit.

Períodos disponíveis, período da DRE, datas do balanço, lista de previstos e
conferência do saldo moravam dentro de ``views/controle_cnpj.py``. Sobem para
cá para que a view e a API do app web chamem a mesma função (uma cópia só).
``hoje`` é injetável para o teste não depender do relógio.
"""
from __future__ import annotations

from datetime import date, timedelta

from core.pj import relatorios as rel
from core.pj import repositorio as repo
from core.pj.plano_contas import PlanoDeContas
from core.pj.simples import estimar_das

_MESES = ["", "jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def rotulo_mes(ano: int, mes: int) -> str:
    return f"{_MESES[mes]}/{ano}"


def periodos_disponiveis(lancs: list[dict], hoje: date | None = None) -> list[tuple[int, int]]:
    """Meses com movimento pago mais o mês de hoje, do mais novo ao mais antigo."""
    hoje = hoje or date.today()
    periodos = set(rel.meses_com_movimento(lancs)) | {(hoje.year, hoje.month)}
    return sorted(periodos, reverse=True)


def periodos_da_escolha(escolha: str, ano: int, mes: int) -> list[tuple[int, int]]:
    """Meses da DRE para "Mês", "Ano" ou "Últimos 12 meses"."""
    if escolha == "Mês":
        return [(ano, mes)]
    if escolha == "Ano":
        return [(ano, m) for m in range(1, 13)]
    out, a, m = [], ano, mes
    for _ in range(12):
        out.append((a, m))
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)
    return out


def datas_do_balanco(lancs: list[dict], hoje: date | None = None) -> list[tuple[str, date]]:
    """Hoje e o último dia de cada mês já fechado com movimento (rótulo, data)."""
    hoje = hoje or date.today()
    datas = [(f"Hoje ({hoje.strftime('%d/%m/%Y')})", hoje)]
    for ano, mes in periodos_disponiveis(lancs, hoje):
        if (ano, mes) >= (hoje.year, hoje.month):
            continue
        fim = date(ano + (mes == 12), mes % 12 + 1, 1) - timedelta(days=1)
        datas.append((f"Fim de {rotulo_mes(ano, mes)}", fim))
    return datas


def previstos_de(lancs: list[dict], plano: PlanoDeContas) -> list[dict]:
    """Contas a pagar e a receber em aberto, no formato de ``core.previstos``."""
    return [{"id": x["id"], "descricao": x["descricao"], "valor": x["valor"],
             "vencimento": x["data"], "categoria": plano.rotulo(x["categoria"]),
             "parcela": x["parcela"], "total_parcelas": x["total_parcelas"]}
            for x in lancs if x["status"] == "previsto"]


def conferencia_saldo(saldos_extrato: list[dict], empresa: dict | None,
                      lancs: list[dict]) -> dict | None:
    """Saldo do último extrato contra o saldo que o app calcula na mesma data.

    ``None`` sem saldo de extrato ou sem saldo de abertura da empresa.
    ``saldos_extrato`` vem do mais novo para o mais antigo.
    """
    if not (saldos_extrato and empresa and empresa.get("saldo_inicial") is not None):
        return None
    ultimo = saldos_extrato[0]
    app = repo.saldo_calculado(empresa, lancs, ultimo["data"])
    dif = round(ultimo["saldo"] - (app or 0.0), 2)
    return {"fecha": abs(dif) < 0.01, "data": ultimo["data"], "saldo_banco": ultimo["saldo"],
            "saldo_app": app, "diferenca": dif}


def periodos_do_ano_ate(hoje: date | None = None) -> list[tuple[int, int]]:
    """Janeiro até o mês de ``hoje``, no mesmo ano (o "no ano" da visão geral)."""
    hoje = hoje or date.today()
    return [(hoje.year, m) for m in range(1, hoje.month + 1)]


def estimativa_do_mes(lancs: list[dict], anexo: str, ano: int, mes: int) -> dict:
    """DAS estimado do mês e o DAS que a conta mostra pago no mês seguinte.

    ``{"estimativa": EstimativaDAS, "das_pago": float, "seguinte": (ano, mes)}``.
    ``seguinte`` é o mês do vencimento; ``das_pago`` é 0.0 se nada foi pago.
    """
    serie = rel.serie_mensal(lancs, date(ano, mes, 1), meses=13)
    anteriores, atual = serie[:-1], serie[-1]
    historico = rel.meses_desde_o_inicio(anteriores, lancs)
    est = estimar_das(anexo, [s["receita_simples"] for s in historico],
                      atual["receita_simples"],
                      folhas_12m_anteriores=[s["folha"] for s in historico])
    seguinte = (ano, mes + 1) if mes < 12 else (ano + 1, 1)
    das_pago = rel.serie_mensal(lancs, date(*seguinte, 1), meses=1)[0]["das_pago"]
    return {"estimativa": est, "das_pago": das_pago, "seguinte": seguinte}
