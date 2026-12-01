"""
tests/test_tesouro_curva_download.py

Novas tentativas no download da curva do Tesouro
(``data_pipeline.jobs.update_tesouro_curva.baixar_csv``). Sem rede e sem
espera real: o módulo ``requests`` e o ``sleep`` são dublês.

Motivo: entre 22/11 e 29/11/2026 o servidor do Tesouro Transparente derrubou a
conexão (``ConnectionResetError(104)``) em cinco runs do Pipeline de Dados, e
o job desistia na primeira queda.
"""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest
import requests

from data_pipeline.jobs import update_tesouro_curva as job


class _Resposta:
    def __init__(self, status: int = 200, content: bytes = b"ok"):
        self.status_code = status
        self._content = content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(f"HTTP {self.status_code}", response=self)

    @property
    def content(self):
        if isinstance(self._content, Exception):
            raise self._content
        return self._content


def _dublê(*roteiro):
    """Módulo ``requests`` falso: cada GET consome um item do roteiro.

    Um item é uma exceção (levantada no GET) ou uma ``_Resposta``.
    """
    chamadas: list[dict] = []
    fila = list(roteiro)

    def get(url, **kwargs):
        chamadas.append({"url": url, **kwargs})
        item = fila.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return SimpleNamespace(get=get, exceptions=requests.exceptions), chamadas


def _reset():
    return requests.exceptions.ConnectionError(
        ("Connection aborted.", ConnectionResetError(104, "Connection reset by peer"))
    )


def test_queda_de_conexao_ganha_nova_tentativa_e_o_csv_chega():
    """O caso real de 28/11: a primeira conexão cai, a segunda entrega."""
    mod, chamadas = _dublê(_reset(), _Resposta(content=b"csv"))
    esperas: list[float] = []

    assert job.baixar_csv(requests_mod=mod, dormir=esperas.append) == b"csv"
    assert len(chamadas) == 2
    assert esperas == [job.DOWNLOAD_ESPERA_BASE_S]


def test_espera_cresce_em_dobro_entre_tentativas():
    mod, _ = _dublê(_reset(), _reset(), _reset(), _Resposta(content=b"csv"))
    esperas: list[float] = []

    job.baixar_csv(requests_mod=mod, tentativas=4, espera_base_s=10, dormir=esperas.append)
    assert esperas == [10, 20, 40]


def test_esgotadas_as_tentativas_a_ultima_excecao_sobe():
    """``run()`` precisa ver a exceção para registrar a falha e o erro."""
    mod, chamadas = _dublê(_reset(), _reset(), _reset())
    esperas: list[float] = []

    with pytest.raises(requests.exceptions.ConnectionError, match="reset by peer"):
        job.baixar_csv(requests_mod=mod, tentativas=3, espera_base_s=1, dormir=esperas.append)
    assert len(chamadas) == 3
    assert len(esperas) == 2  # não dorme depois da última


@pytest.mark.parametrize("erro", [
    requests.exceptions.ReadTimeout("lento"),
    requests.exceptions.ConnectTimeout("sem resposta"),
    requests.exceptions.ChunkedEncodingError("corpo cortado"),
])
def test_tempo_esgotado_e_corpo_cortado_tambem_repetem(erro):
    mod, chamadas = _dublê(erro, _Resposta(content=b"csv"))
    assert job.baixar_csv(requests_mod=mod, dormir=lambda _s: None) == b"csv"
    assert len(chamadas) == 2


def test_queda_no_meio_do_corpo_repete_o_download_inteiro():
    """O ``Retry`` do urllib3 para no cabeçalho; este laço cobre a leitura."""
    cortado = _Resposta(content=requests.exceptions.ChunkedEncodingError("cortado"))
    mod, chamadas = _dublê(cortado, _Resposta(content=b"csv"))
    assert job.baixar_csv(requests_mod=mod, dormir=lambda _s: None) == b"csv"
    assert len(chamadas) == 2


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_http_transitorio_repete(status):
    mod, chamadas = _dublê(_Resposta(status=status), _Resposta(content=b"csv"))
    assert job.baixar_csv(requests_mod=mod, dormir=lambda _s: None) == b"csv"
    assert len(chamadas) == 2


@pytest.mark.parametrize("status", [403, 404])
def test_http_que_nao_muda_sozinho_falha_na_hora(status):
    """URL do dataset mudou ou acesso negado: repetir só atrasaria o aviso."""
    mod, chamadas = _dublê(_Resposta(status=status), _Resposta(content=b"csv"))
    esperas: list[float] = []

    with pytest.raises(requests.exceptions.HTTPError):
        job.baixar_csv(requests_mod=mod, dormir=esperas.append)
    assert len(chamadas) == 1
    assert esperas == []


def test_erro_de_programacao_nao_vira_nova_tentativa():
    mod, chamadas = _dublê(ValueError("bug"), _Resposta(content=b"csv"))
    with pytest.raises(ValueError):
        job.baixar_csv(requests_mod=mod, dormir=lambda _s: None)
    assert len(chamadas) == 1


def test_get_separa_tempo_de_conexao_do_de_leitura_e_se_identifica():
    mod, chamadas = _dublê(_Resposta(content=b"csv"))
    job.baixar_csv(requests_mod=mod, dormir=lambda _s: None)
    assert chamadas[0]["url"] == job.CSV_URL
    assert chamadas[0]["timeout"] == job.DOWNLOAD_TIMEOUT
    assert chamadas[0]["headers"]["User-Agent"] == job.USER_AGENT


def test_tentativas_abaixo_de_um_ainda_fazem_uma_chamada():
    mod, chamadas = _dublê(_Resposta(content=b"csv"))
    assert job.baixar_csv(requests_mod=mod, tentativas=0, dormir=lambda _s: None) == b"csv"
    assert len(chamadas) == 1


# ─────────────────────────────────────────────────────────────────────────────
# O caminho de produção: run() passa pelo download com novas tentativas
# ─────────────────────────────────────────────────────────────────────────────

def _csv_de_hoje() -> bytes:
    hoje = date.today().strftime("%d/%m/%Y")
    return (
        "Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;"
        "PU Compra Manha;PU Venda Manha;PU Base Manha\n"
        f"Tesouro Selic;01/03/2031;{hoje};0,07;0,08;19759,78;19740,7;19740,7\n"
    ).encode("utf-8")


def _isolar_banco(monkeypatch, gravados: list):
    import data_pipeline.utils.db_utils as db_utils

    monkeypatch.setattr(db_utils, "get_pipeline_engine", lambda: object())
    monkeypatch.setattr(job, "ensure_schema", lambda _engine: None)
    monkeypatch.setattr(job, "chaves_detidas", lambda _engine: frozenset())

    def gravar(_engine, registros, **_kw):
        gravados.extend(registros)
        return len(registros), 0

    monkeypatch.setattr(job, "gravar", gravar)
    monkeypatch.setattr("time.sleep", lambda _s: None)


def test_run_sobrevive_a_uma_queda_de_conexao(monkeypatch):
    gravados: list = []
    _isolar_banco(monkeypatch, gravados)
    roteiro = [_reset(), _Resposta(content=_csv_de_hoje())]

    def get(*_a, **_k):
        item = roteiro.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(requests, "get", get)

    resultado = job.run()

    assert resultado["status"] == "success"
    assert resultado["records_inserted"] == 1
    assert len(gravados) == 1


def test_run_registra_falha_quando_todas_as_tentativas_caem(monkeypatch):
    gravados: list = []
    _isolar_banco(monkeypatch, gravados)

    def sempre_cai(*_a, **_k):
        raise _reset()

    monkeypatch.setattr(requests, "get", sempre_cai)

    resultado = job.run()

    assert resultado["status"] == "failed"
    assert "reset by peer" in resultado["error_message"]
    assert gravados == []
