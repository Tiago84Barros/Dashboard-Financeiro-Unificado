import pandas as pd
import pytest

from data_pipeline.market.fii_pit import reconstruct_snapshots


def test_reconstruct_snapshots_uses_latest_observation_and_exposure(monkeypatch):
    prices = pd.DataFrame([
        {"ticker": "TEST11", "date": "2025-01-02", "close": 100.0,
         "adjusted_close": 100.0, "volume": 1_000, "source": "test"},
        {"ticker": "TEST11", "date": "2025-01-31", "close": 101.0,
         "adjusted_close": 101.0, "volume": 1_100, "source": "test"},
    ])
    observations = pd.DataFrame([
        {"ticker": "TEST11", "metric_name": "nav_per_share", "value_numeric": 90.0,
         "value_text": None, "value_json": None, "reference_date": "2024-12-01",
         "knowledge_at": "2024-12-05T00:00:00Z", "availability_quality": "verified_publication",
         "source": "old"},
        {"ticker": "TEST11", "metric_name": "nav_per_share", "value_numeric": 100.0,
         "value_text": None, "value_json": None, "reference_date": "2024-12-31",
         "knowledge_at": "2025-01-10T00:00:00Z", "availability_quality": "verified_publication",
         "source": "latest"},
    ])
    exposures = pd.DataFrame([
        {"ticker": "TEST11", "exposure_type": "asset_class", "exposure_name": "credit",
         "exposure_weight": 0.20, "reference_date": "2024-12-01",
         "knowledge_at": "2024-12-05T00:00:00Z", "availability_quality": "verified_publication",
         "source": "old"},
        {"ticker": "TEST11", "exposure_type": "asset_class", "exposure_name": "credit",
         "exposure_weight": 0.80, "reference_date": "2024-12-31",
         "knowledge_at": "2025-01-10T00:00:00Z", "availability_quality": "verified_publication",
         "source": "latest"},
        {"ticker": "TEST11", "exposure_type": "manager", "exposure_name": "Gestora PIT",
         "exposure_weight": 1.0, "reference_date": "2024-12-31",
         "knowledge_at": "2025-01-10T00:00:00Z", "availability_quality": "verified_publication",
         "source": "latest"},
    ])
    funds = pd.DataFrame([{"ticker": "TEST11", "tipo": "tijolo"}])

    def fake_score(rows, **_kwargs):
        assert rows[0]["nav_per_share"] == 100.0
        assert rows[0]["tipo"] == "papel"
        assert rows[0]["manager"] == "Gestora PIT"
        return [{
            **rows[0], "type_score": 50.0, "confidence": 0.8, "coverage": 0.9,
            "critical_coverage": 0.9, "components": {}, "score_inputs": {},
            "missing_metrics": [], "data_readiness_status": "ready",
        }]

    monkeypatch.setattr("data_pipeline.market.fii_pit.score_fiis_by_type", fake_score)

    snapshots = reconstruct_snapshots(
        prices, pd.DataFrame(), observations, exposures, funds,
        start="2025-01-01", end="2025-01-31",
    )

    assert len(snapshots) == 1
    assert snapshots[0]["ticker"] == "TEST11"
    assert snapshots[0]["fii_type"] == "papel"
    assert snapshots[0]["portfolio_input_json"]["manager"] == "Gestora PIT"


def test_rental_share_enters_the_row_only_after_publication(monkeypatch):
    """A fração de imóvel para renda segue o mesmo corte PIT das métricas.

    Publicada depois da decisão, ela não existe para a carteira daquela data,
    e o fundo de obra continua na máscara de setor por cautela.
    """
    from core.fii_lookthrough import dimension_is_applicable

    prices = pd.DataFrame([
        {"ticker": "OBRA11", "date": day, "close": 100.0,
         "adjusted_close": 100.0, "volume": 1_000, "source": "test"}
        for day in ("2025-01-02", "2025-01-31", "2025-02-03", "2025-02-28")
    ])
    observations = pd.DataFrame([
        {"ticker": "OBRA11", "metric_name": "pct_imoveis_renda", "value_numeric": 0.0,
         "value_text": None, "value_json": None, "reference_date": "2025-01-31",
         "knowledge_at": "2025-02-10T00:00:00Z",
         "availability_quality": "verified_publication", "source": "cvm_informe_mensal"},
    ])
    funds = pd.DataFrame([{"ticker": "OBRA11", "tipo": "tijolo"}])
    rows_by_date: dict[str, dict] = {}

    def fake_score(rows, *, as_of, **_kwargs):
        rows_by_date[as_of.isoformat()] = rows[0]
        return [{
            **rows[0], "type_score": 50.0, "confidence": 0.8, "coverage": 0.9,
            "critical_coverage": 0.9, "components": {}, "score_inputs": {},
            "missing_metrics": [], "data_readiness_status": "ready",
        }]

    monkeypatch.setattr("data_pipeline.market.fii_pit.score_fiis_by_type", fake_score)
    reconstruct_snapshots(prices, pd.DataFrame(), observations, pd.DataFrame(), funds,
                          start="2025-01-31", end="2025-02-28")

    janeiro, fevereiro = rows_by_date["2025-01-31"], rows_by_date["2025-02-28"]
    assert "pct_imoveis_renda" not in janeiro
    assert dimension_is_applicable(janeiro, "sector") is True
    assert fevereiro["pct_imoveis_renda"] == 0.0
    assert dimension_is_applicable(fevereiro, "sector") is False


def _cenario_limite_de_idade(monkeypatch, limite):
    """Fundo com 14 meses de preço e provento; observações novas e velhas.

    A decisão é 28/02/2021. ``dy_12m`` tem valor calculado; uma observação de
    jan/2021 (próxima) e outra de out/2020 (velha) disputam o lugar dele.
    ``nav_per_share`` não tem valor calculado: só a observação o fornece.
    """
    meses = pd.date_range("2020-01-31", periods=14, freq="ME")
    prices = pd.DataFrame({"ticker": "IDAD11", "date": meses, "close": 100.0,
                           "adjusted_close": 100.0, "volume": 1000.0,
                           "source": "test"})
    dividends = pd.DataFrame([
        {"ticker": "IDAD11", "type": "RENDIMENTO",
         "ex_date": str((m - pd.Timedelta(days=10)).date()),
         "event_date": str((m - pd.Timedelta(days=10)).date()),
         "payment_date": str(m.date()), "amount": 0.8}
        for m in meses])
    linhas = [
        ("dy_12m", 0.99, "2020-10-15"),            # velha: 136 dias antes
        ("nav_per_share", 90.0, "2020-10-15"),     # velha, sem valor calculado
        ("liquidez_diaria", 123.0, "2021-02-20"),  # nova: 8 dias antes
        ("price", 77.0, "2020-10-15"),             # velha, mas preço não é calculado
    ]
    observations = pd.DataFrame([
        {"ticker": "IDAD11", "metric_name": nome, "value_numeric": valor,
         "value_text": None, "value_json": None, "reference_date": ref,
         "knowledge_at": "2021-02-21T00:00:00Z",
         "availability_quality": "verified_publication", "source": "test"}
        for nome, valor, ref in linhas])
    funds = pd.DataFrame([{"ticker": "IDAD11", "tipo": "tijolo"}])
    vistas: dict[str, dict] = {}

    def fake_score(rows, **_kwargs):
        vistas.update(rows[0])
        return [{**rows[0], "type_score": 50.0, "confidence": 0.8, "coverage": 0.9,
                 "critical_coverage": 0.9, "components": {}, "score_inputs": {},
                 "missing_metrics": [], "data_readiness_status": "ready"}]

    monkeypatch.setattr("data_pipeline.market.fii_pit.score_fiis_by_type", fake_score)
    reconstruct_snapshots(prices, dividends, observations, pd.DataFrame(), funds,
                          decision_dates=["2021-02-28"],
                          idade_maxima_observacao_dias=limite)
    return vistas


def test_sem_limite_a_observacao_velha_sobrepoe_o_calculado(monkeypatch):
    """Produção: ``None`` mantém a regra de sempre (a observação ganha)."""
    linha = _cenario_limite_de_idade(monkeypatch, None)
    assert linha["dy_12m"] == 0.99
    assert linha["nav_per_share"] == 90.0
    assert linha["liquidez_diaria"] == 123.0
    # o limite vale só para as seis métricas calculadas: preço velho segue valendo
    assert linha["price"] == 77.0
    assert linha["price"] == 77.0


def test_limite_de_idade_poupa_o_calculado_e_mantem_o_que_nao_tem_calculo(monkeypatch):
    """Com limite de 45 dias, a observação velha não sobrepõe o calculado.

    Sem valor calculado ela ainda vale; a nova sempre vale.
    """
    linha = _cenario_limite_de_idade(monkeypatch, 45)
    assert linha["dy_12m"] != 0.99
    assert linha["dy_12m"] == pytest.approx(0.096, rel=1e-6)
    assert linha["nav_per_share"] == 90.0
    assert linha["liquidez_diaria"] == 123.0
    # o limite vale só para as seis métricas calculadas: preço velho segue valendo
    assert linha["price"] == 77.0
