"""A "Casa Exemplo", fictícia: 120.000 em 12 parcelas na tabela SAC, com um mês de obra antes."""
from datetime import date
from decimal import Decimal as D

from tests.lote_exemplo import DIVIDA, linha_vinculo, registro

HOJE = date(2030, 4, 20)
CONTRATO = {**DIVIDA, "id": "dc", "asset_id": "casa", "type": "financing",
            "terms_source": "contrato, tabela SAC", "index_code": "nenhum",
            "original_amount": D(120_000), "interest_rate": D(1), "total_installments": 12,
            "start_date": date(2029, 10, 14), "end_date": date(2030, 11, 14)}
#: Vencimento e valor pago: a prestação calculada mais 100 de seguro e tarifa.
PAGAS = ((date(2029, 12, 14), 11_300), (date(2030, 1, 14), 11_200), (date(2030, 2, 14), 11_100),
         (date(2030, 3, 14), 11_000), (date(2030, 4, 14), 10_900))


def parcela(em, valor, id=None, descricao="Banco Exemplo"):
    return {**linha_vinculo(id or f"p{em:%y%m%d}", "parcela", -D(valor), em, descricao), "asset_id": "casa"}


def casa(divida=None, imovel=None, **troca):
    return registro(**{
        "imovel": {"id": "casa", "name": "Casa Exemplo", "kind": "casa", "purpose": "moradia",
                   "area_m2": D(100), "purchase_price": D(150_000), "acquired_on": date(2029, 10, 14),
                   "sale_fee_pct": None, **(imovel or {})},
        "avaliacao": None, "dividas": [{**CONTRATO, **(divida or {})}], "saldos": [],
        "vinculos": [parcela(em, v) for em, v in PAGAS], **troca})
