"""Importação manual de investimentos: B3/XP/Rico, Tesouro Direto e Nomad.

As regras moram aqui para a tela do Streamlit (``views/configuracoes.py``) e a
web (``api/configuracoes_investimentos.py``) chamarem as MESMAS funções:

* qual arquivo é de qual tipo -> ``planejar_lote_b3`` / ``planejar_lote_tesouro``
  (detecção pelo conteúdo, sem gravar nada);
* importar um arquivo -> ``executar_importacao_investimento`` (parser, trava
  contra dois cliques, ``data_update_logs`` e ``data_freshness_status``);
* importar um lote -> ``executar_lote`` (ordem fixa e um recálculo no fim);
* recalcular a carteira -> ``recalcular_carteira``.

A importação usa apenas arquivos exportados pela pessoa: nada aqui pede senha
de B3, XP, Nomad ou banco, nem acessa esses sites.
"""
from __future__ import annotations

from core.config import settings

# ═══════════════════════════════════════════════════════════════════════════════
# Importação de Investimentos (B3 Negociação, B3 Movimentação, XP, Nomad)
# ═══════════════════════════════════════════════════════════════════════════════

# Os três extratos emitidos pelo investidor.b3.com.br não têm bloco próprio:
# entram pelo uploader único "Dados Históricos B3", que descobre o tipo de
# cada arquivo pelo nome da aba (data_pipeline/importers/investments/
# b3_sniffer.py). O Relatório Consolidado carrega o nome da XP, mas sai do
# mesmo lugar que os outros dois e chega ao usuário no mesmo download — pedir
# que ele separe o lote por marca é pedir que ele saiba algo que o arquivo já
# diz. Os cfg seguem aqui, com os mesmos campos dos demais, porque
# `executar_importacao_investimento` é compartilhada — e é ela que mantém
# `data_update_logs` e `data_freshness_status` registrando as três fontes
# separadamente.
#
# `skip_recompute` existe porque um lote pode trazer vários arquivos: o
# recálculo da carteira roda uma vez no fim, não uma vez por arquivo.
B3_JOBS: dict[str, dict[str, str]] = {
    "b3_neg": {
        "key":         "b3_neg",
        "label":       "B3 — Negociação",
        "file_types":  "xlsx",
        "parser_attr": "parse_b3_negociacao",
        "job_name":    "import_b3_negociacao",
        "table_name":  "investment_transactions",
        "source_name": "B3 — Negociação (manual)",
        "skip_recompute": True,
    },
    "b3_mov": {
        "key":         "b3_mov",
        "label":       "B3 — Movimentação",
        "file_types":  "xlsx",
        "parser_attr": "parse_b3_movimentacao",
        "job_name":    "import_b3_movimentacao",
        "table_name":  "dividends, investment_transactions, investment_movement_events",
        "source_name": "B3 — Movimentação (manual)",
        "skip_recompute": True,
    },
    # Sem `needs_filename`: o extrato Posição Detalhada carrega a data no
    # cabeçalho ("Conta: … | 21/09/2026, 18:45"), e o nome exportado é sempre
    # "PosicaoDetalhada.xlsx" — inferir a data do nome daria a mesma data para
    # todo extrato, e `report_date` está na chave única do snapshot.
    "b3_pos": {
        "key":         "b3_pos",
        "label":       "B3 — Posição Detalhada",
        "file_types":  "xlsx",
        "parser_attr": "parse_b3_posicao_detalhada",
        "job_name":    "import_b3_posicao_detalhada",
        "table_name":  "portfolio_position_snapshots",
        "source_name": "B3 — Posição Detalhada (manual)",
        "skip_recompute": True,
    },
    # `needs_filename` aqui é obrigatório, não conveniência: o extrato
    # "Posição" é o único que não declara a data em NENHUMA célula — ela vive
    # no nome do download ("posicao-2026-10-27-08-15-29.xlsx"), com a data de
    # exportação em docProps como reserva. Sem o nome, só a reserva sobra, e um
    # arquivo renomeado ficaria sem data nenhuma.
    "b3_posi": {
        "key":         "b3_posi",
        "label":       "B3 — Posição (por classe de ativo)",
        "file_types":  "xlsx",
        "parser_attr": "parse_b3_posicao",
        "job_name":    "import_b3_posicao",
        "table_name":  "portfolio_position_snapshots",
        "source_name": "B3 — Posição (manual)",
        "needs_filename": True,
        "skip_recompute": True,
    },
    # `needs_filename` não é cosmético: `_parse_report_date` infere a data do
    # snapshot do NOME do arquivo (mensal-2026-janeiro → 31/01/2026). Entregar
    # só os bytes faria todo relatório cair em `date.today()`, e a chave única
    # de `portfolio_position_snapshots` inclui `report_date` — um histórico
    # inteiro viraria um único snapshot sobrescrito, sem erro visível.
    "xp_csl": {
        "key":         "xp_csl",
        "label":       "XP — Relatório Consolidado",
        "file_types":  "xlsx",
        "parser_attr": "parse_xp_consolidado",
        "job_name":    "import_xp_consolidado",
        "table_name":  "portfolio_position_snapshots",
        "source_name": "XP — Consolidado (manual)",
        "needs_filename": True,
        "skip_recompute": True,
    },
    # Extrato de CAIXA da conta na Rico. Só os proventos pagos viram dado —
    # nota de corretagem sem ativo, TED, taxa e aluguel ficam de fora (ver o
    # docstring do parser). Reconhecido pelo conteúdo: a aba se chama
    # "Planilha1".
    "rico_cc": {
        "key":         "rico_cc",
        "label":       "Rico — Extrato da conta",
        "file_types":  "xlsx",
        "parser_attr": "parse_rico_extrato_conta",
        "job_name":    "import_rico_extrato_conta",
        "table_name":  "dividends",
        "source_name": "Rico — Extrato da conta (manual)",
        "skip_recompute": True,
    },
}

# Ordem de execução do lote, independente da ordem em que os arquivos foram
# soltos no uploader: Negociação é a fonte canônica das compras e vendas, e
# ordem fixa garante que o mesmo conjunto de arquivos produza sempre o mesmo
# resultado.
#
# O Consolidado vem por último porque a aba "Proventos Recebidos" deduplica
# contra os proventos da Movimentação: rodando antes dela, o lote gravaria o
# mesmo provento duas vezes quando os dois arquivos cobrissem o mesmo mês.
# A Posição Detalhada e a Posição são fotos e não deduplicam contra nada:
# entram por último, junto do Consolidado, depois das duas fontes de evento.
# Entre as duas fotos a ordem não muda resultado — cada uma grava com a sua
# própria `source_table` e nenhuma sobrescreve a outra —, mas fica fixa para o
# mesmo lote produzir sempre o mesmo log.
#
# O extrato da conta da Rico vem depois da Movimentação pelo mesmo motivo do
# Consolidado: os dois deduplicam pela chave canônica, e a Movimentação traz o
# provento com a quantidade e a instituição que o extrato de caixa às vezes não
# tem — quando os dois cobrem o mesmo pagamento, fica a linha da B3.
B3_ORDEM: tuple[str, ...] = (
    "b3_neg", "b3_mov", "xp_csl", "rico_cc", "b3_pos", "b3_posi",
)


# Jobs do lote do Tesouro Direto. Mesma mecânica dos extratos da B3: um único
# uploader recebe os dois documentos misturados e o tipo sai do conteúdo, não da
# caixa que o usuário escolheu.
#
# Eles não são substitutos um do outro. O Consolidado é a fotografia da posição
# e alimenta `portfolio_position_snapshots`; o Analítico é um arquivo por título
# e é o único que traz taxa contratada e data de aplicação de cada lote
# (`tesouro_lots`). Quem tem só o Consolidado não consegue marcar a mercado.
TESOURO_JOBS: dict[str, dict] = {
    "tesouro_direto": {
        "key":         "tesouro_direto",
        "label":       "Tesouro Direto — Extrato Consolidado",
        "file_types":  "xlsx",
        "parser_attr": "parse_tesouro_direto",
        "job_name":    "import_tesouro_direto",
        "table_name":  "portfolio_position_snapshots",
        "source_name": "Tesouro Direto — Extrato Consolidado (manual)",
    },
    "tesouro_analitico": {
        "key":         "tesouro_analitico",
        "label":       "Tesouro Direto — Extrato Analítico",
        "file_types":  "xlsx",
        "parser_attr": "parse_tesouro_analitico",
        "job_name":    "import_tesouro_analitico",
        "table_name":  "tesouro_lots",
        "source_name": "Tesouro Direto — Extrato Analítico (manual)",
        # O parser não infere nada do nome, mas o usa como rótulo em toda
        # mensagem de erro. Entregando só os bytes, um lote de dez títulos
        # reportaria dez falhas todas chamadas "extrato.xlsx" — e o usuário
        # não saberia qual arquivo reenviar.
        "needs_filename": True,
    },
}

# Ordem fixa de execução do lote, independente da ordem de upload. Os dois
# gravam em tabelas diferentes e não disputam linha nenhuma, então a ordem aqui
# não protege contra duplicidade — ela garante que o mesmo conjunto de arquivos
# produza sempre o mesmo resultado e o mesmo relatório na tela.
TESOURO_ORDEM: tuple[str, ...] = ("tesouro_direto", "tesouro_analitico")


INVESTIMENTO_UPLOADS: list[dict[str, str]] = [
    {
        "key":         "nomad",
        "label":       "🌎 Dados Históricos Internacionais (.pdf)",
        "help":        "Notas de negociação em PDF exportadas pela Nomad. "
                       "Aceita vários arquivos de uma vez — todos são "
                       "importados no mesmo lote, com resumo consolidado.",
        "file_types":  "pdf",
        "parser_attr": "parse_nomad_pdf",
        "job_name":    "import_nomad_pdf",
        "table_name":  "investment_transactions",
        # O rótulo visível mudou; `source_name` NÃO muda. Ele é a chave que
        # `data_update_logs` e `data_freshness_status` já carregam — renomeá-lo
        # abriria uma segunda linha de histórico e a primeira ficaria congelada
        # na data da última importação, parecendo fonte abandonada.
        "source_name": "Nomad — Notas PDF (manual)",
        "multi_file":  True,
    },
]


def planejar_lote(
    arquivos: list[tuple[str, bytes]],
    ordem: tuple[str, ...],
    detector,
    listar_abas,
) -> tuple[list[tuple[str, str, bytes]], list[tuple[str, list[str]]]]:
    """Separa arquivos por tipo detectado, em ordem canônica.

    Devolve `(planejados, recusados)`:
      * `planejados` — `[(chave, nome, bytes), …]` já ordenado por `ordem`,
        preservando a ordem de upload dentro de cada tipo.
      * `recusados`  — `[(nome, abas_encontradas), …]` para os arquivos sem
        assinatura conhecida. Eles não chegam a nenhum parser.

    Função pura (sem banco, sem Streamlit) justamente para que a ordem de
    execução possa ser testada sem infraestrutura. Uma chave que o detector
    devolva e que não esteja em `ordem` cai em recusados: a lista de ordem é
    quem decide o que este lote sabe importar.
    """
    por_tipo: dict[str, list[tuple[str, bytes]]] = {k: [] for k in ordem}
    recusados: list[tuple[str, list[str]]] = []

    for nome, dados in arquivos:
        chave = detector(dados)
        if chave in por_tipo:
            por_tipo[chave].append((nome, dados))
        else:
            recusados.append((nome, listar_abas(dados)))

    planejados = [
        (chave, nome, dados)
        for chave in ordem
        for nome, dados in por_tipo[chave]
    ]
    return planejados, recusados


def planejar_lote_b3(
    arquivos: list[tuple[str, bytes]],
    detector=None,
    listar_abas=None,
) -> tuple[list[tuple[str, str, bytes]], list[tuple[str, list[str]]]]:
    """`planejar_lote` com o detector dos extratos da B3."""
    if detector is None or listar_abas is None:
        from data_pipeline.importers.investments.b3_sniffer import (
            detect,
            sheet_names,
        )
        detector = detector or detect
        listar_abas = listar_abas or sheet_names
    return planejar_lote(arquivos, B3_ORDEM, detector, listar_abas)


def planejar_lote_tesouro(
    arquivos: list[tuple[str, bytes]],
    detector=None,
    listar_abas=None,
) -> tuple[list[tuple[str, str, bytes]], list[tuple[str, list[str]]]]:
    """`planejar_lote` com o detector dos extratos do Tesouro Direto."""
    if detector is None or listar_abas is None:
        from data_pipeline.importers.investments.tesouro_sniffer import (
            detect,
            sheet_names,
        )
        detector = detector or detect
        listar_abas = listar_abas or sheet_names
    return planejar_lote(arquivos, TESOURO_ORDEM, detector, listar_abas)


def consolidar_resultados_lote(
    resultados: list[tuple[str, str, dict]], fonte: str,
) -> dict:
    """Soma os resumos de um lote num único resumo, para exibição."""
    contadores = (
        "records_imported",
        "transactions_imported",
        "incomes_imported",
        "positions_imported",
        "duplicates_skipped",
        "rows_skipped",
        "events_recorded",
    )
    total: dict = {k: 0 for k in contadores}
    total["errors"] = []
    total["avisos"] = []
    status_vistos: set[str] = set()

    for _chave, nome, summary in resultados:
        for k in contadores:
            total[k] += int(summary.get(k, 0) or 0)
        status_vistos.add(summary.get("status", "failed"))
        for erro in (summary.get("errors") or []):
            total["errors"].append(f"{nome}: {erro}")
        for aviso in (summary.get("avisos") or []):
            total["avisos"].append(f"{nome}: {aviso}")

    if status_vistos <= {"success"}:
        total["status"] = "success"
    elif "success" in status_vistos or "partial_success" in status_vistos:
        total["status"] = "partial_success"
    else:
        total["status"] = "failed"

    total["source"] = fonte
    return total


def consolidar_resultados_b3(resultados: list[tuple[str, str, dict]]) -> dict:
    """`consolidar_resultados_lote` com o rótulo do lote da B3."""
    return consolidar_resultados_lote(resultados, "Dados Históricos B3")


def executar_importacao_investimento(cfg: dict, payload) -> dict:
    """
    Roda o parser correspondente e registra o resultado no painel de
    atualização (data_update_logs + data_freshness_status).

    `payload` é bytes (upload único) ou list[(filename, bytes)] (Nomad
    multi-arquivo). O parser correspondente sabe normalizar.
    """
    from datetime import datetime, timezone

    from core.database import get_engine
    from core.import_guard import serialized_import
    from data_pipeline.importers.investments import (
        parse_b3_movimentacao,
        parse_b3_negociacao,
        parse_b3_posicao,
        parse_b3_posicao_detalhada,
        parse_nomad_pdf,
        parse_rico_extrato_conta,
        parse_tesouro_analitico,
        parse_tesouro_direto,
        parse_xp_consolidado,
    )
    from data_pipeline.utils.logging_utils import (
        log_finish,
        log_start,
        update_freshness,
    )

    parsers = {
        "parse_b3_negociacao":   parse_b3_negociacao,
        "parse_b3_movimentacao": parse_b3_movimentacao,
        "parse_b3_posicao":      parse_b3_posicao,
        "parse_b3_posicao_detalhada": parse_b3_posicao_detalhada,
        "parse_xp_consolidado":  parse_xp_consolidado,
        "parse_rico_extrato_conta": parse_rico_extrato_conta,
        "parse_tesouro_direto":  parse_tesouro_direto,
        "parse_tesouro_analitico": parse_tesouro_analitico,
        "parse_nomad_pdf":       parse_nomad_pdf,
    }
    parser = parsers[cfg["parser_attr"]]

    engine = get_engine()
    if engine is None:
        return {
            "status": "failed",
            "source": cfg["job_name"],
            "records_imported": 0,
            "transactions_imported": 0,
            "incomes_imported": 0,
            "positions_imported": 0,
            "duplicates_skipped": 0,
            "rows_skipped": 0,
            "errors": ["Banco não configurado."],
        }

    started = datetime.now(tz=timezone.utc)
    log_id = log_start(cfg["table_name"], cfg["source_name"], cfg["job_name"])

    try:
        with serialized_import(
            engine,
            f"settings-investment-{cfg['job_name']}",
            settings.OWNER_USER_ID,
            payload,
        ):
            summary = parser(payload, engine)
    except Exception as exc:  # noqa: BLE001
        summary = {
            "status": "failed",
            "source": cfg["job_name"],
            "records_imported": 0,
            "transactions_imported": 0,
            "incomes_imported": 0,
            "positions_imported": 0,
            "duplicates_skipped": 0,
            "rows_skipped": 0,
            "errors": [f"Erro na importação: {type(exc).__name__}"],
        }

    log_finish(
        log_id,
        status=summary.get("status", "failed"),
        records_inserted=int(summary.get("records_imported", 0)),
        records_updated=0,
        records_failed=int(summary.get("rows_skipped", 0)),
        error_message=("; ".join(summary.get("errors", [])[:3]) or None),
        started_at=started,
    )
    update_freshness(
        cfg["table_name"], cfg["source_name"], cfg["job_name"],
        status=summary.get("status", "failed"),
        records_inserted=int(summary.get("records_imported", 0)),
        records_updated=0,
        records_failed=int(summary.get("rows_skipped", 0)),
        error_message=("; ".join(summary.get("errors", [])[:3]) or None),
        frequency="manual",
    )

    # Recalcula portfolio_positions automaticamente se gravamos novas
    # operacoes — assim a Carteira reflete imediatamente o que foi importado.
    # `skip_recompute` marca as fontes que entram por lote (B3): o recálculo
    # roda uma vez no fim do lote, não uma vez por arquivo.
    if (
        not cfg.get("skip_recompute")
        and summary.get("status") in ("success", "partial_success")
        and int(summary.get("transactions_imported", 0))
        + int(summary.get("events_recorded", 0) or 0) > 0
        and settings.OWNER_USER_ID
    ):
        from data_pipeline.importers.investments.positions import recompute_for_user
        recompute_summary = recompute_for_user(engine, settings.OWNER_USER_ID)
        summary["_positions_recompute"] = recompute_summary

    summary["_executed_at_local"] = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    return summary


def executar_lote(
    arquivos: list[tuple[str, bytes]],
    lote: dict,
    *,
    importar=None,
) -> dict:
    """Detecta, importa em ordem fixa e recalcula a carteira uma única vez.

    ``importar`` troca a importação de um arquivo (padrão:
    ``executar_importacao_investimento``); a tela do Streamlit passa a sua,
    para os testes que a substituem continuarem valendo.
    """
    from datetime import datetime

    if importar is None:
        importar = executar_importacao_investimento
    jobs = lote["jobs"]
    planejados, recusados = lote["planejador"](arquivos)

    resultados: list[tuple[str, str, dict]] = []
    for chave, nome, dados in planejados:
        cfg = jobs[chave]
        payload = (nome, dados) if cfg.get("needs_filename") else dados
        summary = importar(cfg, payload)
        resultados.append((chave, nome, summary))

    consolidado = consolidar_resultados_lote(resultados, lote["fonte"])
    consolidado["_por_arquivo"] = [
        (nome, jobs[chave]["label"], summary)
        for chave, nome, summary in resultados
    ]
    consolidado["_recusados"] = recusados
    consolidado["_executed_at_local"] = datetime.now().strftime(
        "%d/%m/%Y %H:%M:%S"
    )

    # Recálculo da carteira: uma vez por lote, e só se alguma operação ou
    # evento corporativo entrou -- a Movimentação quase não grava operação,
    # mas o desdobro e a bonificação dela mudam o preço médio. O lote do
    # Tesouro grava snapshot e lote, não operação — ele passa reto por aqui
    # sem precisar de exceção própria.
    if (
        consolidado["transactions_imported"] + consolidado["events_recorded"] > 0
        and settings.OWNER_USER_ID
    ):
        from core.database import get_engine
        from data_pipeline.importers.investments.positions import (
            recompute_for_user,
        )
        engine = get_engine()
        if engine is not None:
            consolidado["_positions_recompute"] = recompute_for_user(
                engine, settings.OWNER_USER_ID
            )

    return consolidado


def recalcular_carteira() -> dict | None:
    """Refaz as posições a partir de todas as operações (custo médio ponderado).

    Devolve ``None`` quando não há banco configurado; senão, o resumo de
    ``recompute_for_user`` (``ok``, ``positions_upserted``,
    ``transactions_loaded``, ``alerts`` ou ``error``).
    """
    from core.database import get_engine
    from data_pipeline.importers.investments.positions import recompute_for_user

    engine = get_engine()
    if engine is None:
        return None
    return recompute_for_user(engine, settings.OWNER_USER_ID)


LOTE_B3: dict = {
    "key":        "b3_unificado",
    "titulo":     "📊 Dados Históricos B3 (.xlsx)",
    "caption":    "investidor.b3.com.br → Extratos e Informativos → "
                  "Negociação, Movimentação, Relatório Consolidado (o da XP), "
                  "Posição Detalhada **ou** Posição — e também o **Extrato da "
                  "conta da Rico** (rico.com.br → Extrato). Envie quantos "
                  "arquivos quiser, dos seis tipos misturados — o app "
                  "identifica cada um pelo conteúdo. Do Extrato da conta só "
                  "entram os rendimentos e dividendos pagos: as compras e "
                  "vendas aparecem ali só como total da nota, sem o ativo, e "
                  "por isso continuam vindo da Negociação. A Posição Detalhada é uma foto da "
                  "carteira: linha sem quantidade (CDB, fundo fechado) e "
                  "ativo já vendido não entram, e a seção Custódia Remunerada "
                  "é ignorada porque repete as mesmas ações de \"Ações\". A "
                  "Posição (uma aba por classe: Ações, Empréstimos, ETF, "
                  "Fundo de Investimento, Renda Fixa, Tesouro Direto) também "
                  "é uma foto, e **mantenha o nome do arquivo** — a data dela "
                  "não está em nenhuma célula, só no nome "
                  "(`posicao-AAAA-MM-DD-…`).",
    "file_types": ["xlsx"],
    "fonte":      "Dados Históricos B3",
    "assunto":    "da B3",
    "jobs":       B3_JOBS,
    "planejador": planejar_lote_b3,
}

LOTE_TESOURO: dict = {
    "key":        "tesouro_unificado",
    "titulo":     "🏦 Dados Históricos Tesouro Direto (.xlsx)",
    "caption":    "tesourodireto.com.br → Meus Investimentos → Extrato "
                  "Consolidado **ou** Extrato Analítico (um por título). "
                  "Envie quantos arquivos quiser, dos dois tipos misturados "
                  "— o app identifica cada um pelo conteúdo. O Consolidado "
                  "dá a posição; o Analítico é o único que traz a taxa "
                  "contratada e a data de cada aplicação, sem as quais não "
                  "há marcação a mercado. Títulos já cobertos por operações "
                  "importadas da B3 são recusados para evitar duplicidade.",
    "file_types": ["xlsx"],
    "fonte":      "Dados Históricos Tesouro Direto",
    "assunto":    "do Tesouro Direto",
    "jobs":       TESOURO_JOBS,
    "planejador": planejar_lote_tesouro,
}
