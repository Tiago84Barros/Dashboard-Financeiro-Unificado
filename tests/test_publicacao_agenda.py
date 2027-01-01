from datetime import datetime, timedelta, timezone

import pytest

from core.publicacao_agenda import (
    ALVOS,
    POR_CHAVE,
    alvos_devidos,
    motivo_para_publicar,
    registrar_resultado,
)

AGORA = datetime(2026, 9, 1, 19, 30, tzinfo=timezone.utc)


def _registro(dias_atras: float, status: str = "ok", **extra) -> dict:
    return {
        "ultima_publicacao": (AGORA - timedelta(days=dias_atras)).isoformat(),
        "ultimo_status": status,
        **extra,
    }


def test_nunca_publicado_esta_devendo():
    alvo = POR_CHAVE["fii_selection"]
    assert motivo_para_publicar(alvo, None, AGORA) == "nunca publicado"
    assert motivo_para_publicar(alvo, {}, AGORA) == "nunca publicado"


def test_dentro_da_cadencia_nao_deve_nada():
    alvo = POR_CHAVE["b3_brapi_anual"]  # semanal
    assert motivo_para_publicar(alvo, _registro(3), AGORA) is None


def test_cadencia_vencida_deve_publicar():
    alvo = POR_CHAVE["b3_brapi_anual"]  # semanal
    motivo = motivo_para_publicar(alvo, _registro(8), AGORA)
    assert motivo is not None and "8d" in motivo


def test_diaria_publicada_ontem_a_noite_esta_devendo_hoje():
    """O defeito real de 01/09/2026: a vitrine diária pulava dia sim, dia não.

    A publicação saiu 31/08 às 20:03 locais e o gatilho seguinte é 01/09 às
    19:30 locais -- 23h27 de idade. Com a régua em horas corridas o alvo era
    pulado por 33 minutos, publicava só no dia 02, e o log não acusava nada:
    pular estava certo pela regra que estava escrita.
    """
    alvo = POR_CHAVE["fii_selection"]
    local = datetime.now().astimezone().tzinfo
    ontem_a_noite = datetime(2026, 8, 31, 20, 3, tzinfo=local)
    gatilho = datetime(2026, 9, 1, 19, 30, tzinfo=local)
    registro = {"ultima_publicacao": ontem_a_noite.isoformat(), "ultimo_status": "ok"}

    assert gatilho - ontem_a_noite < timedelta(days=1)  # a armadilha
    motivo = motivo_para_publicar(alvo, registro, gatilho)
    assert motivo is not None and "1d" in motivo


def test_regime_estavel_nao_depende_do_jitter_do_agendador():
    """Publicando todo dia no mesmo horário, a idade é exatamente 24h.

    Ficar acima ou abaixo do limite passaria a ser decidido por segundos de
    atraso do agendador -- e um atraso de dois segundos apagaria a publicação
    do dia inteiro. Dia de calendário não tem essa borda.
    """
    alvo = POR_CHAVE["fii_selection"]
    local = datetime.now().astimezone().tzinfo
    ontem = datetime(2026, 8, 31, 19, 30, tzinfo=local)
    for atraso in (timedelta(seconds=-2), timedelta(0), timedelta(seconds=2)):
        gatilho = datetime(2026, 9, 1, 19, 30, tzinfo=local) + atraso
        registro = {"ultima_publicacao": ontem.isoformat(), "ultimo_status": "ok"}
        assert motivo_para_publicar(alvo, registro, gatilho) is not None


def test_publicado_hoje_mais_cedo_nao_republica():
    """Dia de calendário afrouxa a régua; não pode afrouxar a ponto de repetir.

    Duas rodadas no mesmo dia -- o gatilho de logon de manhã e o das 19:30 --
    não podem republicar a mesma vitrine diária.
    """
    alvo = POR_CHAVE["fii_selection"]
    local = datetime.now().astimezone().tzinfo
    manha = datetime(2026, 9, 1, 8, 15, tzinfo=local)
    noite = datetime(2026, 9, 1, 19, 30, tzinfo=local)
    registro = {"ultima_publicacao": manha.isoformat(), "ultimo_status": "ok"}
    assert motivo_para_publicar(alvo, registro, noite) is None


def test_o_dia_e_o_local_e_nao_o_utc():
    """O gatilho é local; a régua tem de ser da mesma grandeza.

    Em UTC-3 a virada do dia UTC cai às 21:00 locais. Uma publicação que termine
    depois disso divide o mesmo dia UTC com o gatilho da noite seguinte -- e a
    cadeia de FIIs leva perto de uma hora, então começar às 19:30 e fechar às
    21:10 não é hipótese remota. Uma régua em UTC pularia esse dia: o mesmo
    defeito, só que mais raro, e por isso mais difícil de enxergar.

    O par é construído no fuso da máquina, então o teste se anula onde a
    distinção não existe (em UTC ela não existe). Pular é honesto; fixar um fuso
    testaria uma máquina imaginária em vez desta.
    """
    local = datetime.now().astimezone().tzinfo
    ultima = datetime(2026, 8, 31, 21, 10, tzinfo=local)
    gatilho = datetime(2026, 9, 1, 19, 30, tzinfo=local)
    if ultima.astimezone(timezone.utc).date() != gatilho.astimezone(timezone.utc).date():
        pytest.skip("o fuso da máquina não separa dia local de dia UTC neste par")

    registro = {"ultima_publicacao": ultima.isoformat(), "ultimo_status": "ok"}
    assert motivo_para_publicar(POR_CHAVE["fii_selection"], registro, gatilho) is not None


def test_falha_anterior_ignora_a_cadencia():
    """Sem isso, um alvo mensal que falhou espera um mês pela nova tentativa.

    É o defeito das duas automações que estavam quebradas em 31/08/2026 sem
    ninguém saber.
    """
    alvo = POR_CHAVE["us_prices"]  # mensal
    registro = _registro(0.1, status="erro")
    assert motivo_para_publicar(alvo, registro, AGORA) == "última tentativa falhou"


def test_maquina_desligada_por_uma_semana_publica_o_que_venceu():
    """A cadência é contra a última publicação, não contra um horário.

    Um agendador puramente horário perderia esses dias em silêncio.
    """
    estado = {a.chave: _registro(7) for a in ALVOS}
    devidos = dict(alvos_devidos(estado, AGORA))
    chaves = {a.chave for a in devidos}
    assert "fii_selection" in chaves  # diária, 7 dias de atraso
    assert "b3_brapi_anual" in chaves  # semanal, exatamente no limite
    assert "us_prices" not in chaves  # mensal, ainda em dia


def test_safra_pit_so_publica_quando_a_versao_muda():
    alvo = POR_CHAVE["us_vintages"]
    registro = _registro(365, versao="0.8.0")
    assert motivo_para_publicar(alvo, registro, AGORA, "0.8.0") is None
    motivo = motivo_para_publicar(alvo, registro, AGORA, "0.9.0")
    assert motivo is not None and "0.9.0" in motivo


def test_safra_pit_sem_versao_conhecida_nao_inventa_publicacao():
    alvo = POR_CHAVE["us_vintages"]
    registro = _registro(365, versao="0.8.0")
    assert motivo_para_publicar(alvo, registro, AGORA, None) is None


def test_registro_ilegivel_ou_futuro_publica_em_vez_de_confiar():
    alvo = POR_CHAVE["fii_selection"]
    assert motivo_para_publicar(alvo, {"ultima_publicacao": "ontem"}, AGORA) == (
        "nunca publicado"
    )
    futuro = {"ultima_publicacao": (AGORA + timedelta(days=2)).isoformat()}
    assert motivo_para_publicar(alvo, futuro, AGORA) == "registro com data futura"


def test_falha_nao_avanca_a_data_de_publicacao():
    """Carimbar a data numa falha tira o alvo da fila sem ele ter publicado."""
    estado = registrar_resultado({}, "fii_selection", ok=False, agora=AGORA)
    registro = estado["fii_selection"]
    assert registro["ultimo_status"] == "erro"
    assert "ultima_publicacao" not in registro
    assert motivo_para_publicar(POR_CHAVE["fii_selection"], registro, AGORA) == (
        "última tentativa falhou"
    )


def test_sucesso_grava_data_e_versao_sem_mutar_o_estado_recebido():
    original = {"us_vintages": {"ultimo_status": "erro"}}
    novo = registrar_resultado(original, "us_vintages", True, AGORA, versao="0.9.0")
    assert original == {"us_vintages": {"ultimo_status": "erro"}}
    assert novo["us_vintages"]["ultimo_status"] == "ok"
    assert novo["us_vintages"]["versao"] == "0.9.0"


def test_forcar_e_apenas_selecionam_sem_consultar_cadencia():
    estado = {a.chave: _registro(0) for a in ALVOS}
    assert alvos_devidos(estado, AGORA) == []
    forcados = alvos_devidos(estado, AGORA, forcar=True, apenas=("b3_brapi_anual",))
    assert [a.chave for a, _ in forcados] == ["b3_brapi_anual"]


@pytest.mark.parametrize("alvo", ALVOS, ids=[a.chave for a in ALVOS])
def test_publicador_que_simula_por_omissao_carrega_apply(alvo):
    """Chamar esses sem --apply sai com código 0 sem publicar nada.

    A rotina marcaria sucesso e a vitrine envelheceria em silêncio -- falha
    que nenhum verificador de "o comando deu certo?" pegaria.
    """
    exige_apply = {
        "scripts.publish_us_score_vintages",
        "scripts.publish_us_delistings",
        "scripts.publish_us_prices_monthly",
        "scripts/publish_b3_metrics_to_supabase.py",
        "scripts/publish_noticias_vitrine.py",
        "scripts/espelhar_supabase_local.py",
        "scripts/compact_remote_brapi_raw.py",
        "scripts/importar_brapi_raw_actions.py",
        "scripts/retirar_brapi_raw_nuvem.py",
        "scripts/backfill_cvm_ipe.py",
        "scripts/publish_b3_brapi_from_local.py",
        "scripts/publish_fii_rendimentos_from_local.py",
    }
    for passo in alvo.passos:
        if set(passo) & exige_apply:
            assert "--apply" in passo, (alvo.chave, passo)


@pytest.mark.parametrize("alvo", ALVOS, ids=[a.chave for a in ALVOS])
def test_ingestao_de_fii_aponta_para_o_armazem(alvo):
    """Sem `--warehouse`, a cadeia bate no Supabase e falha onde já falhou.

    Foram 10 execuções diárias do `market-refresh.yml` batendo em
    `relation "market.fii_source_releases" does not exist`: das 22 tabelas
    `market.fii*`, 18 só existem no armazém local.
    """
    for passo in alvo.passos:
        if passo and passo[0] == "run_market_ingest.py":
            assert "--warehouse" in passo, (alvo.chave, passo)


def test_toda_chave_e_unica_e_tem_cadencia_coerente():
    assert len({a.chave for a in ALVOS}) == len(ALVOS)
    for alvo in ALVOS:
        if alvo.por_versao:
            assert alvo.versao_de, f"{alvo.chave} sem fonte de versão"
        else:
            assert alvo.cadencia_dias and alvo.cadencia_dias > 0


def test_artefato_declarado_e_rastreavel_pelo_git():
    """Artefato ignorado pelo git seria recusado por `git add` toda madrugada.

    E o modo de falhar é ruim: a vitrine vai para o Supabase, a rotina reclama
    do commit, e o caminho declarado parece certo -- o `.gitignore` é o último
    lugar em que se procura. `data/public/` já foi ignorado inteiro uma vez.
    """
    import subprocess
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[1]
    declarados = sorted({caminho for alvo in ALVOS for caminho in alvo.artefatos})
    assert declarados, "nenhum alvo declara artefato; o teste perdeu o objeto"

    for caminho in declarados:
        assert (raiz / caminho).exists(), f"{caminho} não existe em disco"
        proc = subprocess.run(["git", "check-ignore", "-q", caminho],
                              cwd=str(raiz), capture_output=True, check=False)
        assert proc.returncode != 0, f"{caminho} está no .gitignore"
        rastreado = subprocess.run(["git", "ls-files", "--error-unmatch", caminho],
                                   cwd=str(raiz), capture_output=True, check=False)
        assert rastreado.returncode == 0, f"{caminho} não está commitado na main"


def test_vitrine_dos_eua_coleta_antes_de_publicar():
    """Sem o `daily` a série parou em 15/09 e o publicador recusou por giro velho.

    A ordem importa: o snapshot lê o preço que o `daily` grava, e o publicador
    lê o snapshot. Publicar sem coletar só renovaria a data sobre o giro velho.
    """
    alvo = POR_CHAVE["us_snapshot"]
    comandos = [p[1] if p[0] == "run_us_ingest.py" else p[0] for p in alvo.passos]
    assert comandos == ["fundamentals", "daily", "enrich", "snapshot",
                        "scripts/publish_us_snapshot_from_local.py"]


def test_fundamentos_dos_eua_entram_na_rotina_com_lote_e_teto_de_tempo():
    """Nenhum alvo reingeria demonstracoes (parada em 02/10/2026).

    Roda depois de `us_sec_filings` (que fornece a lista de 10-K/10-Q novos),
    com lote e teto de minutos: a tarefa agendada mata a rotina em 4 h.
    """
    ordem = [a.chave for a in ALVOS]
    assert ordem.index("us_sec_filings") < ordem.index("us_snapshot")
    passo = POR_CHAVE["us_snapshot"].passos[0]
    assert passo[:2] == ("run_us_ingest.py", "fundamentals")
    assert "--novos" in passo and "--no-prices" in passo and "--warehouse" in passo
    assert int(passo[passo.index("--limit") + 1]) <= 1000
    assert 0 < int(passo[passo.index("--max-minutos") + 1]) <= 60


def test_cadencia_dos_eua_cabe_no_teto_do_giro_com_folga():
    """Publicar no ritmo do teto do giro vence no meio do ciclo."""
    from core.us_liquidity import LIQUIDITY_MAX_AGE_DAYS

    alvo = POR_CHAVE["us_snapshot"]
    assert alvo.cadencia_dias * 2 < LIQUIDITY_MAX_AGE_DAYS


def test_desempenho_da_carteira20_roda_depois_do_pregao_e_do_cdi():
    """Lê os ZIPs do COTAHIST que o `b3_pregao` baixa e o CDI do `cdi_diario`;
    antes deles, o gráfico ficaria um pregão para trás."""
    ordem = [a.chave for a in ALVOS]
    i = ordem.index("carteira20_desempenho")
    assert ordem.index("b3_pregao") < i and ordem.index("cdi_diario") < i
    assert i < ordem.index("b3_brapi")
    alvo = POR_CHAVE["carteira20_desempenho"]
    assert alvo.cadencia_dias == 1
    assert alvo.artefatos == ("data/public/carteira20_desempenho.json",)


def test_medicao_da_carteira20_roda_depois_do_ipca_e_do_desempenho():
    """Lê as mesmas fontes do desempenho diário e o IPCA do `macro_brasil`."""
    ordem = [a.chave for a in ALVOS]
    i = ordem.index("carteira20_medicao")
    assert ordem.index("macro_brasil") < i and ordem.index("carteira20_desempenho") < i
    assert i < ordem.index("b3_brapi")
    alvo = POR_CHAVE["carteira20_medicao"]
    assert alvo.cadencia_dias == 1
    assert alvo.artefatos == ("data/public/carteira20_medicao.json",)


def test_indices_de_referencia_dos_eua_sao_coletados_derivados_e_publicados_todo_dia():
    # O S&P 500 nunca chegava à Curva de capital: `us_prices` publica a cada
    # 30 dias e nenhum passo baixava o preço dos índices nem derivava o mensal.
    from core.us_benchmark import US_BENCHMARKS

    alvo = POR_CHAVE["us_benchmarks"]
    simbolos = sorted(s for s in US_BENCHMARKS.values() if s)
    assert alvo.cadencia_dias == 1 and alvo.precisa_armazem
    coleta, mensal, publica = alvo.passos
    assert coleta[:3] == ("run_us_ingest.py", "prices", "--warehouse")
    assert mensal[:3] == ("run_us_ingest.py", "monthly", "--warehouse")
    assert publica[:3] == ("-m", "scripts.publish_us_prices_monthly", "--apply")
    for passo in (coleta, mensal):
        assert sorted(passo[passo.index("--tickers") + 1:]) == simbolos
    assert sorted(publica[i + 1] for i, a in enumerate(publica)
                  if a == "--simbolo") == simbolos
    # Antes da republicação mensal, para que ela já leve os índices frescos.
    chaves = [a.chave for a in ALVOS]
    assert chaves.index("us_benchmarks") < chaves.index("us_prices")


def test_artefato_pendente_nao_avanca_a_data_e_volta_para_a_fila():
    """13/11/2026: o publicador rodou, o estado disse "ok" e o artefato não
    chegou à main. Publicado é quando o artefato está na origin."""
    original = {"cdi_diario": _registro(0.5)}
    novo = registrar_resultado(original, "cdi_diario", True, AGORA, versao="2",
                               artefato_pendente=True)
    registro = novo["cdi_diario"]

    assert registro["ultimo_status"] == "artefato_pendente"
    assert registro["ultima_tentativa"] == AGORA.isoformat()
    assert registro["ultima_publicacao"] == original["cdi_diario"]["ultima_publicacao"]
    assert "versao" not in registro
    # Dentro da cadência, mas devido: o artefato da main é o velho.
    assert motivo_para_publicar(POR_CHAVE["cdi_diario"], registro, AGORA) == (
        "artefato não chegou à main")


#: Publicadores que gravam a B3 no Supabase. Diretriz do usuário de 15/11/2026:
#: o Supabase free não recebe atualização (salvo o que o usuário sobe pela
#: interface), e o app4 lê do armazém. Os scripts seguem no repositório para
#: uso manual. O que não pode é a rotina voltar a chamá-los toda noite.
PUBLICADORES_B3_PARA_SUPABASE = (
    "scripts/publish_b3_cotacao_from_local.py",
    "scripts/publish_b3_brapi_from_local.py",
    "scripts/publish_b3_metrics_to_supabase.py",
    "scripts/publish_b3_vintages_from_local.py",
)


def test_rotina_nao_grava_a_b3_no_supabase():
    chamados = [(a.chave, p) for a in ALVOS for p in a.passos
                if set(p) & set(PUBLICADORES_B3_PARA_SUPABASE)]
    assert chamados == []
    assert "b3_metrics" not in POR_CHAVE
    assert "b3_vintages" not in POR_CHAVE


def test_rendimentos_dos_fiis_voltam_depois_da_ingestao():
    """Autorização de 01/01/2027: só esta parte volta, e com o dado do dia."""
    chaves = [a.chave for a in ALVOS]
    assert chaves.index("fii_rendimentos") > chaves.index("fii_ingest")
    assert POR_CHAVE["fii_rendimentos"].cadencia_dias == 1


def test_curva_do_tesouro_roda_no_pc_com_o_mesmo_job_do_github():
    """Plano B de 29/11/2026: o Tesouro derruba as conexões do GitHub.

    O alvo chama o MESMO job do `data_pipeline.yml`, sem armazém e sem
    `--force`: se o GitHub já baixou a curva no dia, o job sai pulado e não
    baixa de novo. Com `--force` o PC rebaixaria o CSV inteiro todo dia.
    """
    alvo = POR_CHAVE["tesouro_curva"]
    assert alvo.passos == (("run_data_updates.py", "--source",
                            "update_tesouro_curva", "--json"),)
    assert "--force" not in alvo.passos[0]
    assert alvo.precisa_armazem is False
    assert alvo.cadencia_dias == 1
    assert alvo.artefatos == ()

    from data_pipeline.orchestrator import _JOB_MAP
    from data_pipeline.update_registry import _DEFAULT_REGISTRY
    assert "update_tesouro_curva" in _JOB_MAP
    assert any(item["job_name"] == "update_tesouro_curva" and item["is_active"]
               for item in _DEFAULT_REGISTRY)


def _rodar_so_a_curva(monkeypatch, *, deve_rodar: bool, status_job: str) -> int:
    """`run_data_updates --source update_tesouro_curva` com o banco isolado."""
    import argparse

    import data_pipeline.orchestrator as orq
    import data_pipeline.update_registry as registro
    import data_pipeline.utils.date_utils as datas
    import data_pipeline.utils.db_utils as db_utils
    import data_pipeline.utils.logging_utils as logs
    import run_data_updates

    item = {"job_name": "update_tesouro_curva", "table_name": "tesouro_market_rates",
            "source_name": "Tesouro Transparente (dados abertos)",
            "frequency": "diario", "is_active": True}
    outro = {**item, "job_name": "update_bcb", "table_name": "macro"}
    rodados: list[str] = []

    monkeypatch.setattr(db_utils, "table_exists", lambda _t: True)
    monkeypatch.setattr(registro, "seed_registry", lambda: None)
    monkeypatch.setattr(registro, "get_registry", lambda active_only=True: [outro, item])
    monkeypatch.setattr(datas, "should_run_job", lambda _i, force=False: deve_rodar)
    monkeypatch.setattr(logs, "log_skipped", lambda *a, **k: None)
    monkeypatch.setattr(logs, "update_freshness", lambda *a, **k: None)

    def _run_job(nome, _item):
        rodados.append(nome)
        return {"job_name": nome, "status": status_job,
                "error_message": "Connection reset by peer" if status_job == "failed" else None}

    monkeypatch.setattr(orq, "_run_job", _run_job)
    codigo = run_data_updates.cmd_run(
        argparse.Namespace(source="update_tesouro_curva", force=False, json=False))
    assert rodados == (["update_tesouro_curva"] if deve_rodar else [])
    return codigo


def test_curva_que_falha_reprova_o_alvo(monkeypatch):
    """Sem código 1 a rotina marcaria a curva em dia com o download caído."""
    assert _rodar_so_a_curva(monkeypatch, deve_rodar=True, status_job="failed") == 1


def test_curva_baixada_passa(monkeypatch):
    assert _rodar_so_a_curva(monkeypatch, deve_rodar=True, status_job="success") == 0


def test_curva_ja_baixada_pelo_github_no_dia_passa_sem_baixar(monkeypatch):
    assert _rodar_so_a_curva(monkeypatch, deve_rodar=False, status_job="success") == 0
