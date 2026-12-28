"""O "Lote Exemplo", fictício: as mesmas linhas para os testes puros, os do banco e a tela."""
from contextlib import contextmanager
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from core import imoveis_dividas_quadro as qd

MES_ANTERIOR, MES, HOJE = date(2030, 3, 10), date(2030, 4, 10), date(2030, 4, 20)
IPCA = {date(2030, 2, 1): D("0.5")}
_SCHEMA = Path(__file__).parents[1] / "supabase_unificado/schema"


# ── linhas em memória ────────────────────────────────────────────────────────

def linha_saldo(em, parcela, restantes, lancamento=None, metodo="calculo", confianca="estimativa",
                saldo=None):
    saldo = parcela * restantes if saldo is None else saldo
    return {"debt_id": "div", "reference_date": em, "installment_full": D(parcela),
            "installments_left": restantes, "balance_full": D(saldo), "method": metodo,
            "source_note": None, "confidence": confianca, "transaction_id": lancamento}


def linha_vinculo(id, papel, valor, em, descricao=None):
    return {"asset_id": "im", "transaction_id": id, "role": papel, "amount": D(valor), "due_date": em,
            "description": descricao}


def linha_solta(id, valor, em, descricao="Pagamento"):
    return {"id": id, "description": descricao, "amount": D(valor), "due_date": em}


DIVIDA = {"id": "div", "asset_id": "im", "active": True, "interest_rate": D("0.5"),
          "index_code": "IPCA", "index_lag_months": 2, "early_discount_pct": D(5),
          "terms_confidence": "fato", "terms_source": "contrato",
          "original_amount": None, "total_installments": None}
AVALIACAO = {"asset_id": "im", "valued_on": date(2030, 4, 1), "value_low": D(60_000),
             "value_high": D(70_000), "source_type": "anuncio", "source_note": None,
             "confidence": "estimativa"}


def linha_oferta(chave, nome, preco, area, **troca):
    return {"asset_id": "im", "item_key": chave, "title": nome, "source_name": "site de exemplo",
            "source_url": "https://anuncios.example/1", "source_date": None,
            "seen_on": date(2030, 4, 15), "confidence": "fato", "active": True, "detail": None,
            "asking_price": D(preco), "area_m2": None if area is None else D(area),
            "installments": None, **troca}


def registro(**troca):
    """Com a parcela e o condomínio de abril já confirmados."""
    base = {
        "imovel": {"id": "im", "name": "Lote Exemplo", "kind": "terreno", "area_m2": D(300),
                   "purchase_price": None, "acquired_on": None, "sale_fee_pct": D(5)},
        "avaliacao": AVALIACAO, "dividas": [DIVIDA],
        "saldos": [linha_saldo(MES_ANTERIOR, 990, 51, "p3"), linha_saldo(MES, 1000, 50, "p4")],
        "vinculos": [linha_vinculo("p4", "parcela", -950, MES),
                     linha_vinculo("c4", "condominio", -300, MES)]}
    return qd.RegistroImovel(**{**base, **troca})


def financiado(divida=None, imovel=None, **troca):
    """Comprado por 40.000, com 80.000 em 100 parcelas de 800. Com a de 1.000, o preço vai a 50.000."""
    base = registro()
    return registro(**{
        "imovel": {**base.imovel, "purchase_price": D(40_000), **(imovel or {})},
        "dividas": [{**DIVIDA, "original_amount": D(80_000), "total_installments": 100,
                     **(divida or {})}], **troca})


# ── banco descartável ────────────────────────────────────────────────────────

@contextmanager
def banco_descartavel(url):
    """Base nova num PostgreSQL local, com o schema até a 096. Some no fim."""
    alvo = make_url(url)
    assert alvo.host in {"localhost", "127.0.0.1"}
    raiz = create_engine(url, isolation_level="AUTOCOMMIT")
    nome = f"imoveis_{uuid4().hex[:12]}"
    with raiz.connect() as conn:
        conn.exec_driver_sql(f"CREATE DATABASE {nome}")
    engine = create_engine(alvo.set(database=nome))
    try:
        preparar_schema(engine)
        yield engine
    finally:
        engine.dispose()
        with raiz.connect() as conn:
            conn.exec_driver_sql(f"DROP DATABASE IF EXISTS {nome} WITH (FORCE)")
        raiz.dispose()


def preparar_schema(engine):
    bruta = engine.raw_connection()
    try:  # a 095 e a 096 têm o próprio BEGIN/COMMIT
        bruta.driver_connection.autocommit = True
        with bruta.cursor() as cursor:
            for papel in ("anon", "authenticated"):  # são do servidor: podem já existir
                cursor.execute(f"DO $$ BEGIN CREATE ROLE {papel}; "
                               "EXCEPTION WHEN duplicate_object OR unique_violation THEN NULL; END $$")
            cursor.execute("CREATE SCHEMA auth; CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql "
                           "STABLE AS 'SELECT NULL::uuid'")
            for arquivo in ("001_core_tables", "002_financial_tables", "003_investment_tables",
                            "004_import_migration_tables", "007_views", "095_imoveis_e_dividas",
                            "096_pesquisa_de_imoveis"):
                cursor.execute((_SCHEMA / f"{arquivo}.sql").read_text(encoding="utf-8"))
    finally:
        bruta.driver_connection.autocommit = False
        bruta.close()


def lancar(engine, ids, valor, em, descricao="Boleto", **troca):
    p = {"id": str(uuid4()), "u": ids["u"], "c": ids["c"], "valor": valor, "em": em, "d": descricao,
         "tipo": "expense", "status": "settled", **troca}
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO transactions (id, user_id, account_id, description, amount, "
                          "due_date, type, status) VALUES (:id, :u, :c, :d, :valor, :em, :tipo, "
                          ":status)"), p)
    return p["id"]


def semear(engine, *, anterior=MES_ANTERIOR, avaliado_em=date(2030, 4, 1), user_id=None):
    """Uma pessoa com o Lote Exemplo parado no saldo do mês anterior (990 x 51)."""
    ids = {"u": user_id or str(uuid4()), "a": str(uuid4()), "d": str(uuid4()), "c": str(uuid4()),
           "em": anterior, "av": avaliado_em}
    ids["mail"] = f"{ids['u']}@example.test"
    with engine.begin() as conn:
        for sql in (
            "INSERT INTO profiles (id, name, email, password_hash) VALUES (:u, 'Teste', :mail, 'x')",
            "INSERT INTO accounts (id, user_id, name, type) VALUES (:c, :u, 'Conta', 'checking')",
            "INSERT INTO real_assets (id, user_id, name, kind, purpose, area_m2, sale_fee_pct) "
            "VALUES (:a, :u, 'Lote Exemplo', 'terreno', 'investimento', 300, 5)",
            "INSERT INTO real_asset_valuations (user_id, asset_id, valued_on, value_low, value_high, "
            "source_type, confidence) VALUES (:u, :a, :av, 60000, 70000, 'anuncio', 'estimativa')",
            "INSERT INTO debts (id, user_id, name, type, outstanding_balance, asset_id, interest_rate, "
            "index_code, index_lag_months, early_discount_pct, terms_confidence, terms_source) "
            "VALUES (:d, :u, 'Lote Exemplo', 'financing', 50490, :a, 0.5, 'IPCA', 2, 5, 'fato', "
            "'contrato')",
            "INSERT INTO debt_balance_snapshots (user_id, debt_id, reference_date, installment_full, "
            "installments_left, balance_full, method, confidence) "
            "VALUES (:u, :d, :em, 990, 51, 50490, 'calculo', 'estimativa')",
        ):
            conn.execute(text(sql), ids)
    return ids
