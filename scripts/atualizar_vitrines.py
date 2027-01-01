"""Orquestrador único das atualizações: roda o que está vencido e avisa.

Substitui o conjunto de rotinas soltas (uma tarefa agendada só para FIIs, um
workflow remoto para o resto) por um ponto único que decide pela cadência de
`core.publicacao_agenda`, publica na ordem, confere pelo leitor da tela e avisa
no Telegram.

Três decisões que valem explicar:

**A cadência é contra a última publicação bem-sucedida, não contra o relógio.**
É o que faz a recuperação por inicialização funcionar sem código extra: rodar
isto ao ligar o computador publica exatamente o que venceu enquanto ele esteve
desligado, seja uma hora ou uma semana. Um agendador puramente horário perderia
o dia e no dia seguinte publicaria como se nada tivesse acontecido.

**O estado é gravado depois de CADA alvo, não no fim.** A rotina pode levar
hora e meia; se a máquina hibernar no meio, o que já publicou tem de continuar
publicado do ponto de vista do agendador. Gravar só no fim faria a execução
seguinte repetir tudo -- e, pior, um travamento recorrente no quinto alvo
deixaria os quatro primeiros sendo republicados para sempre sem nunca chegar ao
quinto.

**Falhar avisa; ficar em dia não avisa.** Em 31/08/2026 duas automações estavam
quebradas há dias sem nunca terem reclamado -- a tarefa de backfill saindo com
código 1 a cada logon e o `market-refresh.yml` acumulando dez execuções em erro.
O oposto também é defeito: avisar todo dia que está tudo bem treina a pessoa a
ignorar a notificação, e aí o aviso de falha some no meio.

Uso:
    python scripts/atualizar_vitrines.py                # publica o que venceu
    python scripts/atualizar_vitrines.py --listar       # só mostra o que deve
    python scripts/atualizar_vitrines.py --apenas fii_selection --forcar
    python scripts/atualizar_vitrines.py --dry-run
    python scripts/atualizar_vitrines.py --sem-vigia      # sem o vigia no fim

Antes de qualquer publicador, a rotina busca a origin/main e confere que o HEAD
a contém (`core.publicacao_git.atualizar_main`). Se faltar commit dela --
divergência, fast-forward recusado, fetch sem rede --, nenhum alvo roda, os
vencidos seguem vencidos e o Telegram avisa "atualização bloqueada".

No fim de toda execução real (não em --listar/--dry-run) roda o vigia de
automações (`scripts/vigia_automacoes.py`): workflows agendados em falha e
publicações acima do limite viram aviso no Telegram. Falha do vigia não
muda o código de saída da rotina.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.publicacao_agenda import (  # noqa: E402
    ALVOS,
    POR_CHAVE,
    alvos_devidos,
    registrar_resultado,
)
from core.publicacao_git import atualizar_main, publicar_artefatos  # noqa: E402

ESTADO = ROOT / "local_staging" / "estado_publicacao.json"
LOG_DIR = ROOT / "local_staging" / "logs"
LOG = LOG_DIR / "atualizacao_vitrines.log"
CONTAINER = "dfu_warehouse"
# O motor do Docker, não o container. São camadas diferentes e falham de jeitos
# diferentes: com o daemon fora do ar, `docker start` nem chega no container.
DOCKER_DESKTOP = Path(r"C:\Program Files\Docker\Docker\Docker Desktop.exe")
# Um alvo travado não pode segurar a fila para sempre: sem teto, um passo que
# nunca retorna deixa todos os alvos seguintes vencidos e silenciosos.
TIMEOUT_PASSO = 90 * 60
# Teto da verificação de frescor de todas as vitrines tocadas na rodada.
TIMEOUT_VERIFICACAO = 30 * 60
# A tarefa agendada "DFU - Atualizar vitrines" tem limite de execução de 4 h e
# MATA a rotina ao estourá-lo: em 05/10/2026 ela caiu às 23:30 no meio do
# `us_snapshot`, e notícias, macro, espelho e CDI não rodaram -- sem
# notificação, porque processo morto não notifica. Depois deste prazo nenhum
# alvo novo começa; os que sobram ficam vencidos para a próxima execução e
# entram na notificação de falha. Quem subir o limite da tarefa passa
# `--prazo-min` junto; 0 desliga.
#
# O prazo só impede alvo NOVO: um alvo longo que começa perto dele ainda pode
# estourar as 4 h. Em 06/12/2026 o `b3_brapi` começou dentro do prazo e foi
# morto às 05h29 -- e, como o commit ficava para o fim, levou junto 18
# artefatos já prontos. Por isso cada artefato vai para a `origin/main` logo
# depois do seu alvo (ver `_publicar`): a morte custa só o alvo em curso.
PRAZO_ROTINA_MIN = 225
# Marca a execução filha de `recarregar`, para ela não recarregar de novo.
_RECARREGADA = "DFU_ROTINA_RECARREGADA"


def prazo_esgotado(inicio: float, prazo_min: int, agora: float) -> bool:
    """Se o prazo da rotina, contado em segundos monotônicos, já passou."""
    return prazo_min > 0 and agora - inicio >= prazo_min * 60


def registrar(mensagem: str) -> None:
    linha = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {mensagem}"
    print(linha, flush=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(linha + "\n")


def _python() -> str:
    """O interpretador desta rotina, não o do PATH.

    O `python` do PATH nesta máquina resolve para a venv do Hermes, que não tem
    sqlalchemy. Foi assim que `run_fii_document_backfill.ps1` passou a sair com
    código 1 a cada logon sem ninguém perceber: o erro é `ModuleNotFoundError`,
    parece problema do projeto e é escolha de interpretador.
    """
    return sys.executable


def daemon_responde() -> bool:
    """O motor do Docker está atendendo?

    Perguntar pelo servidor, e não pelo cliente: `docker version` sozinho
    responde com o daemon morto (imprime a versão do cliente e sai 1). É o
    `{{.Server.Version}}` que exige resposta do outro lado do pipe.
    """
    try:
        proc = subprocess.run(
            ["docker", "version", "--format", "{{.Server.Version}}"],
            capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0 and bool((proc.stdout or "").strip())


def daemon_pronto(espera_max: int = 300) -> bool:
    """Garante o motor do Docker de pé, subindo o Docker Desktop se preciso.

    Daemon fora do ar não é "container parado", e tratar os dois como a mesma
    coisa custa a execução inteira: `docker start` devolve erro de conexão, a
    espera por saúde que vem depois gasta os 600s perguntando por um serviço que
    não existe, e o log culpa o container -- que está intacto.

    Isto existe por incidente. Em 01/09/2026, no primeiro logon depois de a
    rotina entrar em produção, o gatilho de inicialização disparou 3 minutos
    depois de entrar na sessão e o Docker Desktop ainda não tinha subido. O
    atraso do gatilho não resolve: ele é uma aposta sobre quanto o Docker demora
    para abrir, e a aposta erra no dia em que a máquina estiver lenta. Esperar
    pelo que se precisa é a versão que não tem palpite dentro.
    """
    if daemon_responde():
        return True
    if not DOCKER_DESKTOP.exists():
        registrar(f"ERRO: motor do Docker fora do ar e {DOCKER_DESKTOP} não existe.")
        return False

    registrar("Motor do Docker fora do ar; abrindo o Docker Desktop.")
    try:
        # Desacoplado de propósito: a rotina não pode ficar presa ao ciclo de
        # vida de uma janela, e o Docker Desktop só sai quando o usuário fecha.
        subprocess.Popen([str(DOCKER_DESKTOP)], close_fds=True,
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    except OSError as exc:
        registrar(f"ERRO: não consegui abrir o Docker Desktop ({exc}).")
        return False

    limite = time.monotonic() + espera_max
    while time.monotonic() < limite:
        time.sleep(10)
        if daemon_responde():
            registrar("Motor do Docker respondeu.")
            return True
    registrar(f"ERRO: o motor do Docker não subiu em {espera_max}s.")
    return False


def armazem_pronto(espera_max: int = 600) -> bool:
    """Sobe o container se preciso e espera ficar saudável.

    Subir o armazém é autorização permanente do usuário: parado, ele trava as
    três publicações de uma vez.
    """
    if not daemon_pronto():
        return False

    def inspecionar(formato: str) -> str:
        try:
            proc = subprocess.run(
                ["docker", "inspect", "-f", formato, CONTAINER],
                capture_output=True, text=True, timeout=30, check=False)
            return (proc.stdout or "").strip() if proc.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            return ""

    if inspecionar("{{.State.Running}}") != "true":
        registrar(f"Armazém parado; subindo {CONTAINER}.")
        try:
            subprocess.run(["docker", "start", CONTAINER],
                           capture_output=True, timeout=120, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            registrar(f"ERRO: não consegui subir o armazém ({exc}).")
            return False

    limite = time.monotonic() + espera_max
    saude = ""
    while time.monotonic() < limite:
        saude = inspecionar("{{.State.Health.Status}}")
        if saude == "healthy":
            return True
        time.sleep(10)
    registrar(f"ERRO: armazém não ficou saudável em {espera_max}s (status={saude!r}).")
    return False


def ler_estado() -> dict:
    if not ESTADO.exists():
        return {}
    try:
        dados = json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        # Estado ilegível é tratado como "nunca publicado": a saída conservadora
        # das duas é publicar. Herdar um arquivo corrompido como "em dia"
        # deixaria as vitrines vencerem em silêncio.
        registrar(f"ATENÇÃO: estado ilegível ({exc}); tratando como primeira execução.")
        return {}
    return dados if isinstance(dados, dict) else {}


def gravar_estado(estado: dict) -> None:
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    temporario = ESTADO.with_suffix(".json.tmp")
    temporario.write_text(json.dumps(estado, indent=2, ensure_ascii=False),
                          encoding="utf-8")
    temporario.replace(ESTADO)


# Onde cada alvo carimba a hora da própria publicação. Serve para semear o
# estado na primeira execução: sem isto, um arquivo de estado vazio faria a
# rotina republicar tudo -- inclusive as 346 mil linhas de `prices_monthly` --
# só porque nunca tinha rodado. O carimbo não é convenção única (`generated_at`,
# `updated_at`, `ingested_at`, `derived_at`, `recorded_at`), então está mapeado
# alvo a alvo em vez de adivinhado.
CARIMBO = {
    "b3_acoes_diario": ("armazem", "SELECT max(completed_at) FROM market.b3_archive_loads WHERE status='completed'"),
    "b3_ttm": ("armazem", "SELECT max(updated_at) FROM market.calculated_metrics WHERE period='ttm'"),
    "fii_ingest": ("armazem", "SELECT max(updated_at) FROM market.fiis"),
    # O segundo passo (ações) é o último a gravar; a carga dele só conclui
    # depois que a de FIIs baixou o ZIP.
    "b3_pregao": ("armazem", "SELECT max(completed_at) FROM market.b3_archive_loads"),
    "fii_documentos": ("armazem",
                       "SELECT max(completed_at) FROM market.fii_cvm_archive_loads "
                       "WHERE archive_kind = 'eventual'"),
    "cvm_ipe": ("armazem", "SELECT max(created_at) FROM public.docs_corporativos"),
    "us_sec_filings": ("armazem", "SELECT max(collected_at) FROM market_us.sec_filings"),
    # A cadeia brapi grava no armazém; o carimbo lê o que ELA produz, e não o
    # que o job do GitHub deixou na vitrine até 05/10/2026.
    "b3_brapi": ("armazem",
                 "SELECT max(observed_at) FROM market.b3_data_readiness_snapshots"),
    "b3_brapi_anual": ("armazem", "SELECT max(updated_at) FROM market.balance_sheets"),
    "fii_selection": ("supabase",
                      "SELECT max(generated_at) FROM market.fii_selection_inputs"),
    "us_snapshot": ("supabase",
                    "SELECT max(generated_at) FROM market_us.company_snapshots"),
    "us_vintages": ("supabase", "SELECT max(created_at) FROM market_us.score_vintages"),
    "us_delistings": ("supabase", "SELECT max(derived_at) FROM market_us.delistings"),
    "us_prices": ("supabase", "SELECT max(ingested_at) FROM market_us.prices_monthly"),
    # Só as linhas dos índices: o max da tabela inteira viria das carteiras e
    # daria o alvo por publicado com o SPY ausente -- o estado de 06/11/2026.
    "us_benchmarks": ("supabase",
                      "SELECT max(ingested_at) FROM market_us.prices_monthly "
                      "WHERE symbol IN ('IWB', 'QQQ', 'SPY')"),
    # `--armazem` apaga e regrava a meta a cada publicação; `publicado_em`
    # nasce com NOW() no armazém, que é onde este alvo escreve.
    "us_painel_armazem": ("armazem",
                          "SELECT max(publicado_em) FROM market_us.score_panel_pub_meta"),
    "noticias_vitrine": ("supabase", "SELECT max(gerada_em) FROM noticias_vitrine_meta"),
    # A mesma marca que o job usa para decidir se roda (`get_registry` junta
    # `data_freshness_status`): última curva baixada com sucesso, pelo GitHub
    # ou por esta máquina. Lido da tabela, a idade do dado
    # (`max(base_date)`) seria sempre de um pregão atrás e o alvo nunca
    # pareceria em dia.
    "tesouro_curva": ("supabase",
                      "SELECT last_success_at FROM data_freshness_status "
                      "WHERE job_name = 'update_tesouro_curva'"),
    "espelho_supabase": ("armazem", "SELECT max(executado_em) FROM public.espelho_supabase_meta"),
    # A poda apaga no Supabase e não deixa carimbo lá; o rastro é o manifesto
    # do arquivamento, gravado no armazém pelo primeiro passo.
    "brapi_raw_actions": ("armazem",
                          "SELECT max(importado_em) FROM market.brapi_actions_importados"),
    "brapi_raw_poda": ("armazem",
                       "SELECT max(archived_at) FROM market.brapi_remote_archive_manifest"),
    # Publica num arquivo do repositório, não numa tabela: o carimbo é o
    # `generated_at` gravado dentro dele.
    "macro_insumos": ("arquivo", "data/public/macro_insumos.json.gz"),
    "cdi_diario": ("arquivo", "data/public/cdi_diario.json.gz"),
    "macro_brasil": ("arquivo", "data/public/macro_brasil.json.gz"),
    "ipca_grupos": ("arquivo", "data/public/ipca_grupos.json.gz"),
    "ipca_catalogo": ("arquivo", "data/public/ipca_catalogo.json.gz"),
    "valuation_historico": ("arquivo", "data/public/valuation_historico.json.gz"),
    "cenarios_analogos": ("arquivo", "data/public/cenarios_analogos.json.gz"),
    "informacoes_recentes": ("arquivo", "data/public/informacoes_recentes.json.gz"),
    "fii_metrics_monthly": ("arquivo", "data/public/fii_metrics_monthly.json.gz"),
    "precos_mensais_b3": ("arquivo", "data/public/precos_mensais_b3.json.gz"),
    "pregoes_recentes_b3": ("arquivo", "data/public/pregoes_recentes_b3.json.gz"),
    "proventos_b3": ("arquivo", "data/public/proventos_b3.json.gz"),
    "carteira20_desempenho": ("arquivo", "data/public/carteira20_desempenho.json"),
    "carteira20_medicao": ("arquivo", "data/public/carteira20_medicao.json"),
    "rag_corpus": ("arquivo", "data/public/rag/manifesto.json"),
    "b3_linhagem": ("arquivo", "data/public/b3_linhagem.json"),
    "etf_dados": ("arquivo", "data/public/etf_dados.json.gz"),
    "detalhe_eua": ("arquivo", "data/public/detalhe_eua.json.gz"),
}


def _carimbo_do_arquivo(relativo: str):
    caminho = ROOT / relativo
    if not caminho.exists():
        return None
    import gzip
    bruto = caminho.read_bytes()
    try:
        dados = json.loads(gzip.decompress(bruto).decode("utf-8"))
    except (OSError, ValueError):
        try:
            dados = json.loads(bruto.decode("utf-8"))  # manifesto do corpus RAG
        except (UnicodeDecodeError, ValueError):
            dados = None
    # Arquivo com ``gerado_em`` ISO no topo (valuation, corpus RAG); senão, o
    # formato próprio dos insumos macro.
    if isinstance(dados, dict) and isinstance(dados.get("gerado_em"), str):
        return datetime.fromisoformat(dados["gerado_em"])
    if isinstance(dados, dict) and dados.get("fonte") == "sidra_7060":
        return None  # catálogo canônico: sem data de geração; a 1ª rodada publica
    if isinstance(dados, dict) and "gerado_em" in dados:
        return None  # arquivo à espera da primeira publicação (CDI, Carteira 20)
    from core.macro_data.insumos_publicados import desserializar
    return desserializar(bruto).gerado_em


def semear(estado: dict, versoes: dict) -> dict:
    """Estado inicial lido dos bancos, não presumido.

    Só preenche o que ainda não tem registro: um alvo já acompanhado pela rotina
    mantém o histórico dela, que é mais confiável que o carimbo da tabela (o
    carimbo diz quando a linha foi escrita, não se a publicação inteira deu
    certo).
    """
    from sqlalchemy import create_engine, text

    from core.database import get_engine
    from scripts.publish_fii_selection_from_local import _warehouse_url

    conexoes: dict[str, object] = {}
    novo = {k: dict(v) for k, v in estado.items()}
    try:
        for chave, (onde, consulta) in CARIMBO.items():
            if novo.get(chave, {}).get("ultima_publicacao"):
                continue
            try:
                if onde == "arquivo":
                    quando = _carimbo_do_arquivo(consulta)
                else:
                    if onde not in conexoes:
                        motor = (get_engine() if onde == "supabase"
                                 else create_engine(_warehouse_url()))
                        conexoes[onde] = motor.connect()
                    quando = conexoes[onde].execute(text(consulta)).scalar()
            except Exception as exc:  # noqa: BLE001
                registrar(f"ATENÇÃO: sem carimbo para {chave} ({exc}); ficará como devido.")
                continue
            if quando is None:
                registrar(f"{chave}: tabela vazia; ficará como devido.")
                continue
            registro = novo.setdefault(chave, {})
            registro["ultima_publicacao"] = quando.isoformat()
            registro["ultimo_status"] = "ok"
            registro["semeado_do_banco"] = True
            if POR_CHAVE[chave].por_versao and versoes.get(chave):
                registro["versao"] = versoes[chave]
            registrar(f"{chave}: semeado com {quando:%Y-%m-%d %H:%M}.")
    finally:
        for conexao in conexoes.values():
            try:
                conexao.close()
            except Exception:  # noqa: BLE001
                pass
    return novo


def versao_corrente(alvo) -> str | None:
    """Lê a versão da metodologia declarada em ``Alvo.versao_de``."""
    if not alvo.versao_de:
        return None
    modulo, _, atributo = alvo.versao_de.partition(":")
    try:
        return str(getattr(__import__(modulo, fromlist=[atributo]), atributo))
    except Exception as exc:  # noqa: BLE001
        registrar(f"ATENÇÃO: não consegui ler {alvo.versao_de} ({exc}).")
        return None


def executar(alvo, ambiente: dict) -> tuple[bool, str]:
    """Roda os passos do alvo em ordem. Um passo que falha aborta os seguintes."""
    teto = (alvo.timeout_passo_min or 0) * 60 or TIMEOUT_PASSO
    for indice, passo in enumerate(alvo.passos, start=1):
        rotulo = " ".join(passo)
        if len(alvo.passos) > 1:
            registrar(f"    passo {indice}/{len(alvo.passos)}: {rotulo}")
        try:
            proc = subprocess.run([_python(), *passo], cwd=str(ROOT), env=ambiente,
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=teto, check=False)
        except subprocess.TimeoutExpired:
            return False, f"passo {indice} ({rotulo}) estourou {teto}s"
        except OSError as exc:
            return False, f"passo {indice} ({rotulo}) não executou: {exc}"
        if proc.returncode != 0:
            cauda = "\n".join(((proc.stderr or proc.stdout or "").strip()
                               ).splitlines()[-8:])
            return False, f"passo {indice} ({rotulo}) saiu com {proc.returncode}\n{cauda}"
        resumo = _resumo_json(proc.stdout)
        if resumo:
            registrar(f"    -> {resumo}")
    return True, ""


def _resumo_json(saida: str) -> str:
    """Última linha JSON da saída, que é onde os publicadores põem o resumo."""
    for linha in reversed((saida or "").splitlines()):
        linha = linha.strip()
        if linha.startswith("{") and linha.endswith("}"):
            try:
                dados = json.loads(linha)
            except ValueError:
                continue
            interessa = ("published_rows", "rows", "validation_status",
                         "publication_ready", "status", "records_updated")
            resumido = {k: v for k, v in dados.items() if k in interessa}
            return json.dumps(resumido or dados, ensure_ascii=False)[:300]
    return ""


def verificar(modulos: set[str], ambiente: dict) -> tuple[bool, str]:
    """Confere as vitrines pelo leitor da tela.

    Publicar sem verificar seria repetir o defeito que originou tudo isto: em
    31/08/2026 a vitrine de FIIs venceu e a tela creditou a falha aos filtros de
    elegibilidade, reprovando os 394 fundos por métrica ausente (PR #190).
    """
    if not modulos:
        return True, ""
    argumentos = []
    for modulo in sorted(modulos):
        argumentos += ["--modulo", modulo]
    # Mesmo defeito do push de 13/11/2026: a `TimeoutExpired` escapando daqui
    # pularia o "=== fim" e a notificação de falha da rodada inteira.
    try:
        proc = subprocess.run(
            [_python(), "scripts/verificar_frescor_vitrines.py", *argumentos],
            cwd=str(ROOT), env=ambiente, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=TIMEOUT_VERIFICACAO,
            check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, (f"REPROVOU  a verificação de frescor não terminou "
                       f"({type(exc).__name__}: {str(exc)[:200]})")
    saida = "\n".join(linha for linha in (proc.stdout or "").splitlines()
                      if linha.startswith(("OK", "REPROVOU")))
    return proc.returncode == 0, saida


def levar_artefatos_ao_repositorio(alvos_ok: list, ao_enviar=None) -> list[str]:
    """Commita e empurra os artefatos dos alvos que publicaram com sucesso.

    `_publicar` chama com um alvo por vez, logo depois de ele publicar: até
    07/12/2026 a chamada era uma só, depois de todos os alvos, e a rotina
    morta no meio (limite de 4 h da tarefa, desligamento) perdia o commit de
    tudo que já estava pronto -- de 02 a 05/12 nenhum artefato chegou à main.

    ``ao_enviar(alvo)`` é chamado quando o artefato do alvo está na
    `origin/main` -- só aí o alvo conta como publicado. Até 13/11/2026 o estado
    gravava "ok" logo depois do publicador; o push do `rag_corpus` não
    respondeu, a exceção derrubou a rotina, e a execução seguinte o achou em
    dia. Cada alvo vai num `try` próprio: a falha de um vira aviso e não
    impede os seguintes, a verificação nem a notificação.

    Existe porque a vitrine de FIIs escreve um arquivo DENTRO do repositório --
    o fallback offline que o app lê quando o Supabase não responde. Ele não pode
    ir para o `.gitignore` (o app lê o arquivo commitado) nem ficar sem commit
    (ele vence por `as_of_date`). Até 02/09/2026 a rotina o deixava sujo na
    árvore de trabalho e alguém commitava à mão, quando lembrava -- foi o que
    aconteceu em 31/08/2026, depois de a vitrine vencer e a tela reprovar os 394
    fundos como se fossem ruins.

    Só entram artefatos de alvo que publicou. Alvo que falhou pode ter deixado o
    arquivo pela metade, e commitar isso publicaria a metade.
    """
    avisos: list[str] = []
    if any(alvo.artefatos for alvo in alvos_ok):
        # A rotina leva horas, e muitos merges caem nessa janela: 61 de ~190
        # desde 01/10/2026 entraram entre 19h e 23h. Commitar em cima de uma
        # main que ficou para trás dá push rejeitado e, na noite seguinte,
        # divergência -- que bloqueia a rotina inteira. Avançar antes do commit
        # fecha quase toda a janela. Uma tentativa só: se falhar, o commit segue
        # como antes e a recusa do push aparece nos avisos.
        sincronia = atualizar_main(ROOT, pausas=())
        registrar(f"  git antes dos artefatos: {sincronia.resumo()}")
    for alvo in alvos_ok:
        if not alvo.artefatos:
            continue
        mensagem = (
            f"chore({alvo.modulo}): republica {alvo.titulo.lower()}\n\n"
            "Commit automatico de scripts/atualizar_vitrines.py. O app publicado\n"
            "le este artefato do repositorio quando o Supabase nao responde, e\n"
            "ele vence por as_of_date: republicar sem commitar deixa a main com\n"
            "um fallback que vai expirar.\n\n"
            "Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
        )
        try:
            resultado = publicar_artefatos(ROOT, alvo.artefatos, mensagem)
            registrar(f"  {alvo.chave}: artefato -> {resultado.resumo()}")
            if not resultado.ok:
                avisos.append(f"{alvo.chave}: {resultado.resumo()}")
                continue
            if ao_enviar is not None:
                ao_enviar(alvo)
        except Exception as exc:  # noqa: BLE001
            aviso = f"{alvo.chave}: {type(exc).__name__}: {exc}"
            registrar(f"  {alvo.chave}: artefato -> ERRO {aviso}")
            avisos.append(aviso)
    return avisos


def notificar(texto: str, assunto: str) -> None:
    try:
        from scripts.notificar import notificar as enviar
        enviar(texto, assunto)
    except Exception as exc:  # noqa: BLE001
        registrar(f"ATENÇÃO: aviso não enviado ({exc}).")


def recarregar(argv) -> int:
    """Roda a rotina de novo num processo novo, que já importa o código puxado.

    `ALVOS` é lido na importação. Sem isto, um alvo que acabou de chegar pela
    `main` só entraria na execução seguinte -- com a rotina diária, um dia
    inteiro de atraso. Foi o que deixou o CDI vazio na tela em 03/10/2026
    depois do merge que criou o alvo `cdi_diario`.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    ambiente = {**os.environ, _RECARREGADA: "1"}
    proc = subprocess.run([_python(), str(Path(__file__).resolve()), *args],
                          cwd=ROOT, env=ambiente, check=False)
    return proc.returncode


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apenas", action="append", dest="apenas",
                   choices=sorted(POR_CHAVE), default=None)
    p.add_argument("--forcar", action="store_true",
                   help="Publica mesmo dentro da cadência.")
    p.add_argument("--listar", action="store_true",
                   help="Mostra o que está devendo e sai, sem publicar.")
    p.add_argument("--dry-run", action="store_true",
                   help="Decide e registra, mas não executa nem grava estado.")
    p.add_argument("--sem-armazem", action="store_true",
                   help="Não sobe nem espera o Docker (para diagnóstico).")
    p.add_argument("--semear", action="store_true",
                   help="Lê dos bancos a data da última publicação de cada alvo "
                        "sem registro e grava o estado inicial.")
    p.add_argument("--sem-vigia", action="store_true",
                   help="Não roda o vigia de automações no fim.")
    p.add_argument("--prazo-min", type=int, default=PRAZO_ROTINA_MIN,
                   help="Depois de tantos minutos, não começa alvo novo "
                        f"(padrão {PRAZO_ROTINA_MIN}; 0 desliga).")
    args = p.parse_args(argv)

    # Antes de decidir o que venceu: a decisão tem de usar a agenda mergeada.
    atualizacao = None
    if not (args.listar or args.dry_run) and not os.environ.get(_RECARREGADA):
        atualizacao = atualizar_main(ROOT)
        if atualizacao.avancou:
            registrar(f"  git: {atualizacao.resumo()}; recarregando com o código novo")
            # O processo filho roda o vigia; rodar aqui também avisaria duas vezes.
            return recarregar(argv)

    try:
        # O resultado vai junto: buscar de novo dentro de `_publicar` só repetiria
        # o fetch -- e, sem rede, as novas tentativas dele.
        return _publicar(args, atualizacao)
    finally:
        # Em toda saída da execução real -- inclusive "nada vencido" e falha --,
        # porque é justamente quando nada publica que a vitrine envelhece calada.
        if not (args.listar or args.dry_run or args.sem_vigia):
            vigiar()


def vigiar() -> None:
    """Roda o vigia de automações isolado: nada que ele faça muda o desfecho.

    Ele lê o estado que esta execução acabou de gravar, então mede a idade já
    depois das publicações de agora.
    """
    try:
        from scripts.vigia_automacoes import vigiar as rodada

        registrar("vigia de automações:")
        rodada(estado_publicacao=ESTADO, saida=registrar)
    except Exception as exc:  # noqa: BLE001
        registrar(f"ATENÇÃO: vigia de automações falhou ({exc}).")


def _publicar(args, atualizacao=None) -> int:
    """Publica o que venceu. `atualizacao` é o `atualizar_main` que `main` já
    fez; ``None`` (processo recarregado, ou chamada direta) faz aqui."""
    agora = datetime.now(timezone.utc)
    inicio = time.monotonic()
    estado = ler_estado()
    apenas = tuple(args.apenas or ())
    versoes = {a.chave: versao_corrente(a) for a in ALVOS if a.por_versao}
    if args.semear:
        estado = semear(estado, versoes)
        gravar_estado(estado)
    devidos = alvos_devidos(estado, agora, versoes, args.forcar, apenas)

    if args.listar:
        for alvo in ALVOS:
            motivo = dict((a.chave, m) for a, m in devidos).get(alvo.chave)
            marca = "DEVE" if motivo else "  ok"
            print(f"{marca}  {alvo.chave:15s} {alvo.titulo:38s} {motivo or ''}")
        return 0

    if not devidos:
        registrar("Nada vencido; nenhuma publicação necessária.")
        return 0

    registrar("=== início: " + ", ".join(f"{a.chave} ({m})" for a, m in devidos))

    if args.dry_run:
        registrar("--dry-run: parando antes de executar.")
        return 0

    # Antes do armazém e de qualquer publicador. Em 26 e 27/10/2026 o checkout
    # estava divergente e sem o PR #558, e a rotina regravou ~26,7 mil linhas de
    # market.income_statements com o LPA 1000x que ele corrigia: rodar o código
    # do disco quando falta commit da origin/main desfaz em produção o que já foi
    # corrigido. Bloquear não grava estado -- os alvos seguem vencidos e a
    # próxima execução os pega. Ver core.publicacao_git.
    if atualizacao is None:
        atualizacao = atualizar_main(ROOT)
    registrar(f"  git: {atualizacao.resumo()}")
    if not atualizacao.pode_publicar:
        pendentes = ", ".join(a.chave for a, _ in devidos)
        registrar(f"=== bloqueada: nenhum alvo rodou; seguem vencidos: {pendentes}")
        notificar("Nenhum publicador rodou: o código do disco não tem tudo o que "
                  "está na origin/main, e publicar com ele pode desfazer uma "
                  "correção já mergeada.\n\n"
                  f"{atualizacao.resumo()}\n\n"
                  f"Seguem vencidos para a próxima execução: {pendentes}"
                  f"\n\nLog: {LOG}",
                  "Dashboard: atualização bloqueada")
        return 1

    if not args.sem_armazem and any(a.precisa_armazem for a, _ in devidos):
        if not armazem_pronto():
            notificar("O armazém local (Docker dfu_warehouse) não subiu -- veja em "
                      f"{LOG} se foi o motor do Docker ou o container. "
                      "Nenhuma vitrine foi publicada.",
                      "Dashboard: atualização bloqueada")
            return 1

    ambiente = dict(os.environ)
    ambiente["PYTHONPATH"] = str(ROOT)
    ambiente["PYTHONIOENCODING"] = "utf-8"

    falhas: list[str] = []
    if not atualizacao.ok:
        # Só passa da guarda com erro o ramo de trabalho que já contém a
        # origin/main: o código está em dia, mas o artefato não será commitado.
        falhas.append(f"main local não atualizada -- {atualizacao.resumo()}")
    publicados: list[str] = []
    modulos: set[str] = set()
    avisos_git: list[str] = []

    def _enviado(alvo) -> None:
        nonlocal estado
        estado = registrar_resultado(estado, alvo.chave, True, agora,
                                     versoes.get(alvo.chave))
        gravar_estado(estado)

    adiados: list[str] = []
    for alvo, motivo in devidos:
        if adiados or prazo_esgotado(inicio, args.prazo_min, time.monotonic()):
            adiados.append(alvo.chave)
            continue
        registrar(f"  {alvo.chave}: {alvo.titulo} -- {motivo}")
        ok, detalhe = executar(alvo, ambiente)
        # Gravado a cada alvo, não no fim: hibernar no meio não pode desfazer o
        # que já foi publicado. Alvo com artefato fica pendente até o artefato
        # chegar à origin/main (ver `levar_artefatos_ao_repositorio`): se a
        # rotina morrer antes, a próxima execução o publica de novo.
        estado = registrar_resultado(estado, alvo.chave, ok, agora,
                                     versoes.get(alvo.chave),
                                     artefato_pendente=ok and bool(alvo.artefatos))
        gravar_estado(estado)
        if ok:
            publicados.append(alvo.chave)
            modulos.add(alvo.modulo)
            registrar(f"  {alvo.chave}: OK")
            # Commit e push AGORA, antes do alvo seguinte: a rotina que morre
            # depois daqui não leva este artefato junto. A falha do git vira
            # aviso e não para a fila; o alvo segue pendente para a próxima.
            # O fast-forward que vem antes do commit pode trazer merge novo, e
            # os alvos seguintes rodam com ele: o código só fica mais novo que
            # o do início, nunca mais velho que a origin/main -- a guarda do
            # topo continua valendo. A versão gravada é a do início; se o merge
            # mudou um publicador, a próxima execução o roda de novo.
            if alvo.artefatos:
                avisos_git.extend(
                    levar_artefatos_ao_repositorio([alvo], ao_enviar=_enviado))
        else:
            falhas.append(f"{alvo.chave}: {detalhe}")
            registrar(f"  {alvo.chave}: FALHOU -- {detalhe}")
    if adiados:
        # Sem registro no estado: seguem vencidos e a próxima execução os pega.
        aviso = (f"prazo de {args.prazo_min} min esgotado; adiados para a "
                 f"próxima execução: {', '.join(adiados)}")
        registrar(f"  {aviso}")
        falhas.append(aviso)

    verificacao_ok, verificacao = verificar(modulos, ambiente)
    if verificacao:
        registrar("verificação:\n" + verificacao)
    if not verificacao_ok:
        falhas.append("verificação de frescor reprovou:\n" + verificacao)
    # Artefato não commitado é falha desta rotina, ainda que a vitrine tenha
    # chegado ao Supabase: o fallback que o app lê continua o velho e vai vencer.
    falhas.extend(f"artefato não publicado -- {aviso}" for aviso in avisos_git)

    registrar("=== fim: "
              f"{len(publicados)} publicado(s), {len(falhas)} falha(s).")

    if falhas:
        notificar("Falhou:\n\n" + "\n\n".join(falhas)
                  + (f"\n\nPublicados: {', '.join(publicados)}" if publicados else "")
                  + f"\n\nLog: {LOG}",
                  "Dashboard: atualização com falha")
        return 1

    # Só avisa quando houve publicação. Aviso diário de "está tudo bem" treina a
    # ignorar a notificação, e aí o aviso de falha some junto.
    notificar("Publicado: " + ", ".join(publicados) + "\n\n" + verificacao,
              "Dashboard: vitrines atualizadas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
