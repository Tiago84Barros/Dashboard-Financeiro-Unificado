import io
import json
import zipfile
from datetime import datetime, timezone

import pytest

from data_pipeline.market.fii_cvm_structured import (
    CvmArchive,
    _property_state,
    _validate_parsed_archive,
    fetch_archive,
    parse_archive,
)


def _archive(kind: str, files: dict[str, str], year: int = 2026) -> CvmArchive:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zipped:
        for name, content in files.items():
            zipped.writestr(name, content.encode("latin-1"))
    raw = buffer.getvalue()
    return CvmArchive(kind, year, "https://cvm.test/archive.zip", raw,
                      datetime(2026, 7, 12, tzinfo=timezone.utc), {}, "sha")


def test_monthly_creates_regulatory_metrics_and_leverage():
    general = (
        "CNPJ_Fundo_Classe;Data_Referencia;Versao;Data_Entrega\n"
        "12.345.678/0001-00;2026-06-30;1;2026-07-05\n")
    complement = (
        "CNPJ_Fundo_Classe;Data_Referencia;Versao;Valor_Ativo;Patrimonio_Liquido;"
        "Valor_Patrimonial_Cotas;Total_Numero_Cotistas;Percentual_Dividend_Yield_Mes\n"
        "12.345.678/0001-00;2026-06-30;1;1000;800;80;100;0.01\n")
    assets = (
        "CNPJ_Fundo_Classe;Data_Referencia;Versao;Total_Passivo;Disponibilidades;"
        "Imoveis_Renda_Acabados;CRI;FII\n"
        "12.345.678/0001-00;2026-06-30;1;200;100;500;300;100\n")
    parsed = parse_archive(_archive("monthly", {
        "inf_mensal_fii_geral_2026.csv": general,
        "inf_mensal_fii_complemento_2026.csv": complement,
        "inf_mensal_fii_ativo_passivo_2026.csv": assets,
    }), {"12345678000100": "TEST11"}, 7)
    values = {row["metric_name"]: row.get("value_numeric") for row in parsed["observations"]}
    assert values["leverage"] == .2
    assert values["nav_per_share"] == 80
    assert values["total_investors"] == 100
    assert all(row["availability_quality"] == "verified_publication"
               for row in parsed["observations"])
    # 500 de imóvel para renda acabado sobre 1000 de classes de ativo.
    assert values["pct_imoveis_renda"] == .5


def _monthly_assets(header: str, values: str) -> dict:
    general = (
        "CNPJ_Fundo_Classe;Data_Referencia;Versao;Data_Entrega\n"
        "12.345.678/0001-00;2026-06-30;1;2026-07-05\n")
    assets = ("CNPJ_Fundo_Classe;Data_Referencia;Versao;" + header + "\n"
              "12.345.678/0001-00;2026-06-30;1;" + values + "\n")
    parsed = parse_archive(_archive("monthly", {
        "inf_mensal_fii_geral_2026.csv": general,
        "inf_mensal_fii_ativo_passivo_2026.csv": assets,
    }), {"12345678000100": "TEST11"}, 7)
    return {row["metric_name"]: row for row in parsed["observations"]}


def test_monthly_rental_share_is_zero_for_development_fund():
    """Obra, estoque e terreno não têm inquilino na CVM: fração zero."""
    observed = _monthly_assets(
        "Disponibilidades;Imoveis_Renda_Acabados;Imoveis_Venda_Construcao;Terrenos",
        "100;0;700;200")

    assert observed["pct_imoveis_renda"]["value_numeric"] == 0.0
    assert observed["pct_imoveis_renda"]["availability_quality"] == "verified_publication"


def test_monthly_rental_share_counts_real_rights_as_possibly_leased():
    observed = _monthly_assets(
        "Disponibilidades;Imoveis_Renda_Acabados;Direitos_Bens_Imoveis;FII",
        "100;0;300;600")

    assert observed["pct_imoveis_renda"]["value_numeric"] == .3


def test_monthly_rental_share_is_absent_when_layout_lacks_the_column():
    """Coluna que o layout do ano não tem não pode virar fração zero."""
    observed = _monthly_assets("Disponibilidades;Terrenos;CRI", "100;400;500")

    assert "pct_imoveis_renda" not in observed


@pytest.mark.parametrize("values", ["100;;900", "100;n/d;900"])
def test_monthly_rental_share_is_absent_when_rental_value_is_blank(values):
    """Coluna presente mas vazia ou ilegível é valor não informado, não zero
    (Codex, PR #692).

    Com zero inventado o fundo saía da máscara de setor/inquilino por um dado
    que a CVM não publicou.
    """
    observed = _monthly_assets("Disponibilidades;Imoveis_Renda_Acabados;Terrenos", values)

    assert "pct_imoveis_renda" not in observed


def test_monthly_rental_share_keeps_blank_real_rights_as_zero():
    """Direito real em branco não derruba a fração: o setor por inquilino só
    existe para imóvel para renda acabado, e esse campo veio informado."""
    observed = _monthly_assets(
        "Disponibilidades;Imoveis_Renda_Acabados;Direitos_Bens_Imoveis;Outros_Direitos_Reais",
        "100;300;;")

    assert observed["pct_imoveis_renda"]["value_numeric"] == .75


def test_quarterly_derives_expiry_indexer_tenant_and_duration():
    common = "12.345.678/0001-00;2026-06-30;1"
    files = {
        "inf_trimestral_fii_geral_2026.csv":
            "CNPJ_Fundo_Classe;Data_Referencia;Versao;Data_Entrega\n" + common + ";2026-07-05\n",
        "inf_trimestral_fii_complemento_2026.csv":
            "CNPJ_Fundo_Classe;Data_Referencia;Versao;Percentual_Vencimento_Receita_FII_Faixa_Ate_3Meses;"
            "Percentual_Vencimento_Receita_FII_Faixa_3a6Meses;Percentual_Indexador_Receita_FII_IPCA;"
            "Percentual_Indexador_Receita_FII_IGPM\n" + common + ";0.1;0.2;0.6;0.4\n",
        "inf_trimestral_fii_ativo_2026.csv":
            "CNPJ_Fundo_Classe;Data_Referencia;Versao;CNPJ_Emissor;Emissao;Serie;Nome_Ativo;Data_Vencimento;Valor\n"
            + common + ";1;E1;S1;CRI A;2029-06-30;600\n"
            + common + ";2;E2;S2;CRI B;2030-06-30;400\n",
        "inf_trimestral_fii_imovel_2026.csv":
            "CNPJ_Fundo_Classe;Data_Referencia;Versao;Nome_Imovel;Endereco;Percentual_Receitas_FII;Percentual_Vacancia\n"
            + common + ";Imóvel A;São Paulo - SP;0.6;0.05\n"
            + common + ";Imóvel B;Rio de Janeiro/RJ;0.4;0.10\n",
        "inf_trimestral_fii_imovel_renda_acabado_inquilino_2026.csv":
            "CNPJ_Fundo_Classe;Data_Referencia;Versao;Setor_Atuacao;Percentual_Receitas_FII\n"
            + common + ";Logística;0.7\n" + common + ";Varejo;0.3\n",
    }
    parsed = parse_archive(_archive("quarterly", files), {"12345678000100": "TEST11"}, 8)
    values = {row["metric_name"]: row.get("value_numeric") for row in parsed["observations"]}
    assert round(values["lease_expiry_concentration_24m"], 6) == .3
    assert round(values["indexer_diversification"], 2) == .48
    assert values["tenant_concentration"] == .7
    assert values["duration_anos"] > 3
    assert round(values["property_diversification"], 2) == .48
    regions = {
        row["exposure_name"]: row["exposure_weight"]
        for row in parsed["exposures"] if row["exposure_type"] == "region"
    }
    assert regions == {"RJ": .4, "SP": .6}


@pytest.mark.parametrize(("row", "expected"), [
    ({"Estado": "Pernambuco"}, "PE"),
    ({"Endereco": "Cabo de Santo Agostinho, Pernambuco, CEP 50000-000"}, "PE"),
    ({"Endereco": "Angra dos Reis - Rio de Janeiro"}, "RJ"),
    ({"Endereco": "Brasília, Distrito Federal"}, "DF"),
    ({"Endereco": "Rua sem município ou UF"}, None),
])
def test_property_state_normalizes_only_explicit_state_evidence(row, expected):
    assert _property_state(row) == expected


def test_financials_maps_auditor_opinion_to_quality():
    csv = ("CNPJ_Fundo_Classe;Data_Referencia;Data_Entrega;Versao;Parecer_Auditor;Link_Download\n"
           "12.345.678/0001-00;2025-12-31;2026-03-30;1;Sem ressalva e sem ênfase;https://x.test/a.pdf\n")
    raw = csv.encode("latin-1")
    archive = CvmArchive("financials", 2026, "https://cvm.test/dfin.csv", raw,
                         datetime(2026, 7, 12, tzinfo=timezone.utc), {}, "sha")
    parsed = parse_archive(archive, {"12345678000100": "TEST11"}, 9)
    values = {row["metric_name"]: row.get("value_numeric") for row in parsed["observations"]}
    assert values["auditor_opinion_quality"] == 1
    assert parsed["documents"][0]["ticker"] == "TEST11"


def test_eventual_documents_measure_disclosure_regularity():
    rows = [
        "CNPJ_FUNDO_CLASSE;TP_FUNDO_CLASSE;DT_COMPTC;DT_RECEB;TP_DOC;ID_DOC;LINK_ARQ"
    ]
    for month in range(1, 13):
        rows.append(
            f"12.345.678/0001-00;FII;2025-{month:02d}-28;2025-{month:02d}-28;"
            f"RELAT GERENCIAL;{month};https://x.test/{month}.pdf"
        )
    rows.append(
        "98.765.432/0001-00;FIAGRO;2025-12-31;2025-12-31;"
        "RELAT GERENCIAL;99;https://x.test/99.pdf"
    )
    raw = ("\n".join(rows) + "\n").encode("latin-1")
    archive = CvmArchive("eventual", 2025, "https://cvm.test/eventual.csv", raw,
                         datetime(2026, 7, 12, tzinfo=timezone.utc), {}, "sha")
    parsed = parse_archive(archive, {
        "12345678000100": "TEST11", "98765432000100": "AGRO11"
    }, 10)
    values = {row["metric_name"]: row.get("value_numeric")
              for row in parsed["observations"]}
    assert values["cvm_event_quality"] == 1
    assert values["cvm_event_document_count"] == 12
    assert len(parsed["documents"]) == 12
    assert all(row["reference_date"] == "2025-12-28"
               for row in parsed["observations"])
    assert all(row["reference_date"] <= row["available_at"][:10]
               for row in parsed["observations"])


def test_monthly_supports_legacy_cnpj_fundo_layout_before_2021():
    general = (
        "CNPJ_Fundo;Data_Referencia;Versao;Data_Entrega\n"
        "12.345.678/0001-00;2020-12-31;1;2021-01-08\n")
    complement = (
        "CNPJ_Fundo;Data_Referencia;Versao;Patrimonio_Liquido;"
        "Valor_Patrimonial_Cotas;Total_Numero_Cotistas\n"
        "12.345.678/0001-00;2020-12-31;1;800;80;100\n")
    assets = (
        "CNPJ_Fundo;Data_Referencia;Versao;Valor_Ativo;Total_Passivo\n"
        "12.345.678/0001-00;2020-12-31;1;1000;200\n")
    parsed = parse_archive(_archive("monthly", {
        "inf_mensal_fii_geral_2020.csv": general,
        "inf_mensal_fii_complemento_2020.csv": complement,
        "inf_mensal_fii_ativo_passivo_2020.csv": assets,
    }, year=2020), {"12345678000100": "TEST11"}, 7)
    values = {row["metric_name"]: row.get("value_numeric")
              for row in parsed["observations"]}
    assert values["nav_per_share"] == 80
    assert values["leverage"] == .2


def test_cvm_archive_uses_conditional_cache_on_not_modified(tmp_path, monkeypatch):
    cache = tmp_path / "monthly" / "2026.zip"
    cache.parent.mkdir(parents=True)
    cache.write_bytes(b"PKcached")
    cache.with_suffix(".zip.headers.json").write_text(
        '{"ETag":"abc","Last-Modified":"Mon, 13 Jul 2026 10:00:00 GMT"}',
        encoding="utf-8")

    class Response:
        status_code = 304

    class Session:
        def __init__(self):
            self.headers = {}

        @staticmethod
        def mount(*args, **kwargs):
            return None

        @staticmethod
        def get(url, timeout, headers, stream):
            assert headers == {"If-None-Match": "abc",
                               "If-Modified-Since": "Mon, 13 Jul 2026 10:00:00 GMT"}
            assert stream is True
            return Response()

    monkeypatch.setattr("requests.Session", Session)
    archive = fetch_archive("monthly", 2026, cache_root=tmp_path)
    assert archive is not None
    assert archive.from_cache is True
    assert archive.content == b"PKcached"


def test_cvm_archive_quality_gate_rejects_empty_structured_partition():
    with pytest.raises(ValueError, match="sem cobertura"):
        _validate_parsed_archive(
            _archive("monthly", {"empty_2026.csv": "a;b\n"}),
            {"observations": [], "exposures": [], "documents": [], "contexts": 0})


def test_cvm_archive_rejects_declared_size_above_limit(tmp_path, monkeypatch):
    class Response:
        status_code = 200
        headers = {"Content-Length": "101"}

        @staticmethod
        def raise_for_status():
            return None

    class Session:
        def __init__(self):
            self.headers = {}

        @staticmethod
        def mount(*args, **kwargs):
            return None

        @staticmethod
        def get(*args, **kwargs):
            return Response()

    monkeypatch.setattr("requests.Session", Session)
    with pytest.raises(ValueError, match="declara 101 bytes"):
        fetch_archive("monthly", 2026, cache_root=tmp_path, max_bytes=100)
    assert not list(tmp_path.rglob("*.zip"))


def test_cvm_archive_uses_last_good_cache_on_interrupted_stream(
    tmp_path, monkeypatch,
):
    requests = __import__("requests")
    cache = tmp_path / "monthly" / "2026.zip"
    cache.parent.mkdir(parents=True)
    cache.write_bytes(b"PKlast-good")

    class Response:
        status_code = 200
        headers = {}

        @staticmethod
        def raise_for_status():
            return None

        @staticmethod
        def iter_content(chunk_size):
            yield b"PKpartial"
            raise requests.exceptions.ChunkedEncodingError("interrompido")

    class Session:
        def __init__(self):
            self.headers = {}

        @staticmethod
        def mount(*args, **kwargs):
            return None

        @staticmethod
        def get(*args, **kwargs):
            return Response()

    monkeypatch.setattr("requests.Session", Session)
    archive = fetch_archive("monthly", 2026, cache_root=tmp_path)
    assert archive is not None
    assert archive.from_cache is True
    assert archive.content == b"PKlast-good"


def test_monthly_publishes_manager_exposure_with_delivery_date():
    """A gestora tem de vir do informe, com knowledge_at da entrega.

    Antes disso a dimensao `manager` so existia no estado corrente da brapi
    (desde 2025-08, knowledge_at de 2026-07), entao toda decisao PIT anterior
    enxergava cobertura zero e o universo elegivel desabava.
    """
    general = (
        "CNPJ_Fundo_Classe;Data_Referencia;Versao;Data_Entrega;"
        "Nome_Administrador;CNPJ_Administrador\n"
        "12.345.678/0001-00;2021-01-01;1;2021-02-12;"
        "RIO BRAVO INVESTIMENTOS DTVM LTDA;72600026000181\n")
    complement = (
        "CNPJ_Fundo_Classe;Data_Referencia;Versao;Valor_Patrimonial_Cotas\n"
        "12.345.678/0001-00;2021-01-01;1;80\n")
    parsed = parse_archive(_archive("monthly", {
        "inf_mensal_fii_geral_2021.csv": general,
        "inf_mensal_fii_complemento_2021.csv": complement,
    }, year=2021), {"12345678000100": "TEST11"}, 7)
    managers = [row for row in parsed["exposures"]
                if row["exposure_type"] == "manager"]
    assert len(managers) == 1
    row = managers[0]
    # mesmo formato que a brapi ja grava: CNPJ so com digitos
    assert row["exposure_name"] == "72600026000181"
    assert row["exposure_weight"] == 1.0
    assert row["knowledge_at"].startswith("2021-02-1")
    assert row["availability_quality"] == "verified_publication"
    assert "RIO BRAVO" in row["metadata_json"]


def test_monthly_manager_falls_back_to_name_when_cnpj_missing():
    general = (
        "CNPJ_Fundo_Classe;Data_Referencia;Versao;Data_Entrega;"
        "Nome_Administrador;CNPJ_Administrador\n"
        "12.345.678/0001-00;2018-03-01;1;2018-04-10;BANCO XPTO DTVM;\n")
    parsed = parse_archive(_archive("monthly", {
        "inf_mensal_fii_geral_2018.csv": general,
    }, year=2018), {"12345678000100": "TEST11"}, 7)
    managers = [row for row in parsed["exposures"]
                if row["exposure_type"] == "manager"]
    assert [row["exposure_name"] for row in managers] == ["BANCO XPTO DTVM"]


def test_monthly_without_administrator_publishes_no_manager():
    general = ("CNPJ_Fundo_Classe;Data_Referencia;Versao;Data_Entrega\n"
               "12.345.678/0001-00;2019-05-01;1;2019-06-10\n")
    parsed = parse_archive(_archive("monthly", {
        "inf_mensal_fii_geral_2019.csv": general,
    }, year=2019), {"12345678000100": "TEST11"}, 7)
    assert not [row for row in parsed["exposures"]
                if row["exposure_type"] == "manager"]


def _monthly_general(segmento: str, mandato: str = "Renda") -> dict:
    general = (
        "CNPJ_Fundo_Classe;Data_Referencia;Versao;Data_Entrega;"
        "Segmento_Atuacao;Mandato\n"
        f"12.345.678/0001-00;2017-07-01;1;2017-08-15;{segmento};{mandato}\n")
    return parse_archive(_archive("monthly", {
        "inf_mensal_fii_geral_2017.csv": general,
    }, year=2017), {"12345678000100": "TEST11"}, 7)


def test_monthly_publishes_cadastral_segment_with_delivery_date():
    """O segmento cadastral do informe mensal vira exposicao `segment`.

    O ZIP da CVM guarda so a ultima versao do trimestral; quando o fundo
    reapresenta, o setor por inquilino passa a ser conhecido meses depois e
    a decisao PIT fica sem setor. O mensal chega no prazo todo mes e traz
    `Segmento_Atuacao`, que e a reserva para esse furo.
    """
    parsed = _monthly_general("Lajes Corporativas")
    segments = [row for row in parsed["exposures"]
                if row["exposure_type"] == "segment"]
    assert len(segments) == 1
    row = segments[0]
    assert row["exposure_name"] == "Lajes Corporativas"
    assert row["exposure_weight"] == 1.0
    assert row["knowledge_at"].startswith("2017-08-1")
    assert row["availability_quality"] == "verified_publication"
    metadata = json.loads(row["metadata_json"])
    assert metadata["scope"] == "cvm_cadastral_segment"
    assert metadata["mandate"] == "Renda"
    # Nao pode entrar como `sector`: o PIT trocaria o setor por inquilino de
    # todo fundo de tijolo pelo rotulo cadastral, que e mais recente.
    assert not [r for r in parsed["exposures"] if r["exposure_type"] == "sector"]


@pytest.mark.parametrize("segmento", [
    "Híbrido", "Hibrido", "Outros", "Multicategoria", "", "Títulos e Val. Mob.",
    "Títulos e Valores Mobiliários",
])
def test_monthly_discards_uninformative_cadastral_segment(segmento):
    parsed = _monthly_general(segmento, mandato="Híbrido")
    assert not [row for row in parsed["exposures"]
                if row["exposure_type"] == "segment"]


def _mensal_com_cotas(cotas: str) -> dict:
    general = (
        "CNPJ_Fundo_Classe;Data_Referencia;Versao;Data_Entrega;Quantidade_Cotas_Emitidas\n"
        f"12.345.678/0001-00;2026-09-01;3;2026-11-04;{cotas}\n")
    complement = (
        "CNPJ_Fundo_Classe;Data_Referencia;Versao;Valor_Ativo;Patrimonio_Liquido;"
        "Valor_Patrimonial_Cotas;Total_Numero_Cotistas\n"
        "12.345.678/0001-00;2026-09-01;3;1000;800;80;100\n")
    parsed = parse_archive(_archive("monthly", {
        "inf_mensal_fii_geral_2026.csv": general,
        "inf_mensal_fii_complemento_2026.csv": complement,
    }), {"12345678000100": "TEST11"}, 7)
    return {row["metric_name"]: row for row in parsed["observations"]}


def test_monthly_emite_cotas_emitidas_com_a_competencia():
    obs = _mensal_com_cotas("18851720")["shares_outstanding"]
    assert obs["value_numeric"] == 18851720
    assert obs["reference_date"] == "2026-09-01"
    assert obs["source"] == "cvm_informe_mensal"


@pytest.mark.parametrize("cotas", ["", "0", "-5"])
def test_monthly_cotas_ausente_ou_invalida_nao_vira_zero(cotas):
    assert "shares_outstanding" not in _mensal_com_cotas(cotas)


def _trimestral_imoveis(linhas: list[str]) -> dict:
    """Informe trimestral sintético só com a tabela de imóveis."""
    common = "12.345.678/0001-00;2026-06-30;1"
    files = {
        "inf_trimestral_fii_geral_2026.csv":
            "CNPJ_Fundo_Classe;Data_Referencia;Versao;Data_Entrega\n" + common + ";2026-07-05\n",
        "inf_trimestral_fii_imovel_2026.csv":
            "CNPJ_Fundo_Classe;Data_Referencia;Versao;Nome_Imovel;Percentual_Receitas_FII;"
            "Percentual_Vacancia;Percentual_Inadimplencia\n"
            + "".join(f"{common};{linha}\n" for linha in linhas),
    }
    parsed = parse_archive(_archive("quarterly", files), {"12345678000100": "TEST11"}, 8)
    return {row["metric_name"]: row for row in parsed["observations"]}


def test_quarterly_vacancia_em_branco_nao_vira_imovel_cheio():
    obs = _trimestral_imoveis(["A;0.5;0.20;0.02", "B;0.3;0.10;0.04", "C;0.2;;"])
    # C (20% do peso) em branco fica fora: média só de A e B, com o peso deles
    assert round(obs["vacancia_fisica"]["value_numeric"], 6) == round((.5*.2 + .3*.1) / .8, 6)
    assert round(obs["delinquency"]["value_numeric"], 6) == round((.5*.02 + .3*.04) / .8, 6)
    assert json.loads(obs["vacancia_fisica"]["metadata_json"])["reported_weight_share"] == .8


def test_quarterly_vacancia_toda_em_branco_nao_e_gravada():
    obs = _trimestral_imoveis(["A;0.6;;", "B;0.4;;"])
    assert "vacancia_fisica" not in obs and "delinquency" not in obs


def test_quarterly_vacancia_zero_informada_continua_zero():
    obs = _trimestral_imoveis(["A;0.6;0;0", "B;0.4;0;0"])
    assert obs["vacancia_fisica"]["value_numeric"] == 0
    assert obs["delinquency"]["value_numeric"] == 0


def test_quarterly_vacancia_com_pouca_cobertura_e_lacuna():
    # só 30% do peso informou: a média descreveria a minoria da carteira
    obs = _trimestral_imoveis(["A;0.3;0.05;0.01", "B;0.7;;"])
    assert "vacancia_fisica" not in obs and "delinquency" not in obs


def test_quarterly_vacancia_e_inadimplencia_tem_coberturas_proprias():
    # vacância informada em tudo; inadimplência só em A (40%): uma não arrasta a outra
    obs = _trimestral_imoveis(["A;0.4;0.10;0.05", "B;0.6;0.20;"])
    assert round(obs["vacancia_fisica"]["value_numeric"], 6) == round(.4*.1 + .6*.2, 6)
    assert "delinquency" not in obs


def test_monthly_liquidez_toda_em_branco_nao_vira_zero():
    em_branco = _monthly_assets(
        "Valor_Ativo;Disponibilidades;Titulos_Publicos;Imoveis_Renda_Acabados", "1000;;;500")
    assert "liquidity_ratio" not in em_branco
    parcial = _monthly_assets(
        "Valor_Ativo;Disponibilidades;Titulos_Publicos;Imoveis_Renda_Acabados", "1000;100;;500")
    assert parcial["liquidity_ratio"]["value_numeric"] == .1
