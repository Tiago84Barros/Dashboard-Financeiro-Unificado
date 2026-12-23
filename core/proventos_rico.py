"""Proventos que a Rico informou pelo Open Finance (aba "Proventos Rico").

Fonte: ``open_finance.proventos`` (migração 093), que guarda tudo o que a
corretora informou, inclusive o que o app já tinha por outra fonte. É a visão da
corretora: os totais de Investimentos continuam saindo de ``public.dividends``,
onde nenhum destes pagamentos é contado duas vezes.

As duas telas (API e Streamlit) usam o mesmo dicionário.
"""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from core.config import settings
from core.proventos import _MESES_PT, _TIPO_LABEL
from core.user_context import user_cache_data

CUSTODIA = "rico"
_FUSO = ZoneInfo("America/Sao_Paulo")

SUBTITULO = ("Créditos que a Rico informou pelo Open Finance. É a visão da corretora: "
             "os totais das outras abas já incluem estes pagamentos, sem repetir.")
SEM_DADOS = "A Rico ainda não informou proventos pelo Open Finance nesta conta."
FALHA = "Não foi possível ler os proventos da Rico agora."

JA_ESTAVA, INCLUIDO, FORA = "Já estava no app", "Incluído pela Rico", "Fora do app"

_SQL = """
    SELECT p.external_id, p.data, p.tipo, p.quantidade, p.total, p.decisao,
           p.dividend_id IS NOT NULL AS no_app, a.ticker, a.name AS nome
      FROM open_finance.proventos p
      JOIN public.assets a ON a.id = p.asset_id
     WHERE p.user_id = :uid AND p.custodia = :custodia
     ORDER BY p.data DESC, a.ticker, p.external_id
"""
# Só chega aqui quem tem provento da própria conta: a data não vaza a de outro usuário.
_SQL_CARGA = """
    SELECT c.inicio_proventos,
           (SELECT max(e.executada_em) FROM open_finance.execucoes e
             WHERE e.carga = c.id AND e.modo = 'gravar' AND e.status = 'ok') AS atualizado_em
      FROM open_finance.custodias c
     WHERE c.id = :custodia
"""


def _hoje() -> date:
    return datetime.now(_FUSO).date()


def _situacao(decisao: str, no_app: bool) -> str:
    if not no_app:
        return FORA
    return INCLUIDO if decisao == "inserido" else JA_ESTAVA


def _mensal(linhas: list[dict], hoje: date) -> list[dict]:
    """Do primeiro mês com crédito até o mês atual; mês sem crédito vale zero."""
    somas: dict[tuple[int, int], float] = {}
    for li in linhas:
        chave = (li["data"].year, li["data"].month)
        somas[chave] = somas.get(chave, 0.0) + li["total"]
    ano, mes = min(somas)
    fim = max(max(somas), (hoje.year, hoje.month))
    serie = []
    while (ano, mes) <= fim:
        serie.append({"rotulo": f"{_MESES_PT[mes]}/{ano % 100:02d}",
                      "total": round(somas.get((ano, mes), 0.0), 2)})
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return serie


def montar(registros, inicio: date | None, atualizado_em: datetime | None, hoje: date) -> dict:
    linhas = [{
        "id": r["external_id"], "data": r["data"], "ticker": r["ticker"], "nome": r["nome"],
        "tipo": _TIPO_LABEL.get(r["tipo"], "Outros"),
        "quantidade": None if r["quantidade"] is None else float(r["quantidade"]),
        "total": float(r["total"]), "situacao": _situacao(r["decisao"], r["no_app"]),
    } for r in registros]
    if not linhas:
        return {"subtitulo": SUBTITULO, "vazio": SEM_DADOS, "resumo": None, "mensal": [],
                "linhas": []}
    do_mes = [li["total"] for li in linhas
              if (li["data"].year, li["data"].month) == (hoje.year, hoje.month)]
    return {
        "subtitulo": SUBTITULO, "vazio": None,
        "resumo": {
            "total": round(sum(li["total"] for li in linhas), 2),
            "total_mes": round(sum(do_mes), 2),
            "pagamentos": len(linhas),
            "ativos": len({li["ticker"] for li in linhas}),
            "incluidos": sum(li["situacao"] == INCLUIDO for li in linhas),
            "desde": (inicio or min(li["data"] for li in linhas)).isoformat(),
            "atualizado_em": (atualizado_em.astimezone(_FUSO).date().isoformat()
                              if atualizado_em else None),
        },
        "mensal": _mensal(linhas, hoje),
        "linhas": [{**li, "data": li["data"].isoformat()} for li in linhas],
    }


@user_cache_data(ttl=300)
def get_proventos_rico() -> dict:
    """Somente SELECT, filtrado pelo dono. Falha de leitura sobe: quem chama avisa."""
    if settings.MOCK_MODE:
        return montar([], None, None, _hoje())
    from sqlalchemy import text

    from core.database import get_engine

    engine = get_engine()
    if engine is None or not settings.OWNER_USER_ID:
        raise RuntimeError("Banco ou usuário indisponível.")
    with engine.connect() as conn:
        registros = conn.execute(
            text(_SQL), {"uid": settings.OWNER_USER_ID, "custodia": CUSTODIA}).mappings().all()
        carga = conn.execute(text(_SQL_CARGA), {"custodia": CUSTODIA}).mappings().first() \
            if registros else None
    return montar(registros, carga and carga["inicio_proventos"],
                  carga and carga["atualizado_em"], _hoje())
