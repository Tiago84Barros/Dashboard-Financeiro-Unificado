"""Régua do alerta do Open Finance. Dados inventados: o repositório é público."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from core.open_finance import saude

AGORA = datetime(2026, 12, 24, 11, 10, tzinfo=timezone.utc)
RODOU = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)


def _linha(carga="rico", status="ok", erro=None, conexao=None, **k):
    return {"carga": carga, "executada_em": RODOU, "status": status, "erro": erro,
            "contagens": {"conexao": conexao} if conexao else {},
            "banco_atualizado_em": RODOU - timedelta(hours=2), **k}


def test_uma_carga_perdida_ja_avisa():
    """Cargas a cada 12 h (migração 097): às 8h10 a das 18h ainda vale até faltar a das 6h."""
    def chaves(horas):
        linhas = [_linha(c, executada_em=AGORA - timedelta(hours=horas)) for c in ("contas", "rico")]
        return [p.chave for p in saude.problemas_open_finance(linhas, AGORA)[0]]

    assert chaves(12.2) == []
    assert chaves(14.2) == [saude.CHAVE_CARGA]


def test_migration_097_agenda_6h_e_18h_sem_criar_outra_tarefa():
    raiz = Path(__file__).resolve().parents[1] / "supabase_unificado/schema"
    novo = (raiz / "097_open_finance_duas_cargas.sql").read_text(encoding="utf-8")
    assert "cron.schedule('open-finance-carga', '0 9,21 * * *'" in novo
    assert "cron.schedule('open-finance-carga'," in (raiz / "092_open_finance_carga.sql").read_text(encoding="utf-8")


def _texto(linha) -> str | None:
    problemas, verificados = saude.problemas_open_finance([linha, _linha("contas")], AGORA)
    assert len(verificados) == 3 and len(problemas) <= 1
    return problemas[0].texto if problemas else None


@pytest.mark.parametrize("linha", [
    _linha(),
    _linha(contagens=None),
    _linha(conexao={"status": "UPDATED", "consentimento_ate": None}),
    _linha(conexao={"status": "UPDATED", "consentimento_ate": "ilegível"}),
    _linha(conexao={"status": "UPDATED", "consentimento_ate": "2027-06-01T00:00:00Z"}),
    # A Pluggy estava atualizando no minuto da carga, e o dado é recente.
    _linha(status="desatualizado", conexao={"status": "UPDATING"}),
])
def test_em_dia_nao_avisa(linha):
    assert _texto(linha) is None


@pytest.mark.parametrize("linha, trecho", [
    (_linha(status="erro", erro="falta_credencial"), "chave de acesso"),
    (_linha(status="erro", erro="pluggy_http_404"), "não liberou a conexão"),
    (_linha(status="erro", erro="pluggy_http_503"), "não respondeu direito"),
    (_linha(status="erro", erro="interno_TypeError"), "a carga falhou"),
    (_linha(status="desatualizado", conexao={"status": "LOGIN_ERROR"}), "conecte de novo"),
    (_linha(status="desatualizado", conexao={"status": "OUTDATED"}), "incompleta"),
    (_linha(status="desatualizado", contagens={"posicoes_sem_valor": 1}), "sem valor"),
    # Investimento sem valor segura a carteira antiga mesmo com o banco atualizando.
    (_linha(status="desatualizado", contagens={
        "posicoes_sem_valor": 1, "conexao": {"status": "UPDATING"}}), "sem valor"),
    (_linha(status="desatualizado", banco_atualizado_em=RODOU - timedelta(days=3)),
     "desde 21/12/2026"),
    (_linha(status="vazio"), "nenhum dado"),
    (_linha(status="travado"), "segurança"),
    (_linha(executada_em=RODOU - timedelta(days=1)), "não roda desde 23/12/2026"),
    (_linha(executada_em=None), "ainda não rodou"),
    (_linha(conexao={"status": "UPDATED", "consentimento_ate": "2027-01-02T00:00:00Z"}),
     "vence em 02/01/2027"),
    (_linha(conexao={"status": "UPDATED", "consentimento_ate": "2026-12-20T00:00:00Z"}),
     "venceu em 20/12/2026"),
])
def test_problema_sai_com_o_nome_da_conexao(linha, trecho):
    texto = _texto(linha)
    assert texto.startswith("Open Finance (Rico): ") and trecho in texto


@pytest.mark.parametrize("contagens, trecho", [
    ({"posicoes_mantidas": 1, "mantidas_desde": "2026-12-20"}, "1 papel sumiu"),
    ({"posicoes_mantidas": 3, "mantidas_desde": "2026-12-20"}, "3 papéis sumiram"),
])
def test_cotas_mantidas_avisam_com_a_data_e_sem_esconder_outro_problema(contagens, trecho):
    chave = "open_finance:Open Finance (Rico):mantidas"
    problemas, verificados = saude.problemas_open_finance([_linha(contagens=contagens)], AGORA)
    assert [p.chave for p in problemas] == [chave] and chave in verificados
    assert trecho in problemas[0].texto and "20/12/2026" in problemas[0].texto
    vencendo = {**contagens, "conexao": {"consentimento_ate": "2027-01-02T00:00:00Z"}}
    assert len(saude.problemas_open_finance([_linha(contagens=vencendo)], AGORA)[0]) == 2
    # Voltou: verificado e sem problema. Falhou: não se sabe, e o aviso continua aberto.
    problemas, verificados = saude.problemas_open_finance([_linha(contagens={"posicoes_mantidas": 0})], AGORA)
    assert problemas == [] and chave in verificados
    assert chave not in saude.problemas_open_finance([_linha(status="erro", contagens=None)], AGORA)[1]


def test_nenhuma_carga_rodou_e_um_aviso_so_e_nao_julga_os_bancos():
    velhas = [_linha(c, executada_em=RODOU - timedelta(days=2)) for c in ("contas", "rico", "xp")]
    problemas, verificados = saude.problemas_open_finance(velhas, AGORA)
    assert [p.chave for p in problemas] == [saude.CHAVE_CARGA] and verificados == {saude.CHAVE_CARGA}
    assert "desde 22/12/2026" in problemas[0].texto


def test_quem_nao_tem_conexao_nao_recebe_nada():
    assert saude.problemas_open_finance([], AGORA) == ([], set())


def test_demonstracao_nao_le_o_banco(monkeypatch):
    import core.database

    monkeypatch.setattr(saude.settings, "MOCK_MODE", True, raising=False)
    monkeypatch.setattr(core.database, "get_engine", lambda: pytest.fail("leu o banco"))
    assert saude.get_alertas_open_finance() == []
