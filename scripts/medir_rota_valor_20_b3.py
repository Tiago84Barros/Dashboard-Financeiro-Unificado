"""Mede a carteira da aba de criação da B3: a rota de valor com até 20 empresas.

A régua é a de `scripts/comparar_estrategias_b3.py` (mesmas safras, custos, IR,
renda e pesos iguais); muda só a composição, que sai da MESMA função da tela
(`core.b3_lista_estudo.estado_do_estudo`): as 20 primeiras empresas da rota, uma
classe de cada, com a regra de bancos e seguradoras. Os cartões da tela leem o
arquivo gravado aqui, para não mostrar número de outra carteira.

Lê a base congelada dos estudos (``core.base_validada``): o código da aba roda
igual, e cada tabela que ele consulta é trocada pela cópia da versão vigente.
Só leitura. Grava ``data/oos_rota_valor_20_b3.json``::

    py -3.12 -m scripts.medir_rota_valor_20_b3 --cache-dir <dir> [--dry-run]

Limites da reconstrução, gravados no arquivo: o volume de cada abril é a mediana
dos seis meses anteriores no armazém local, e o cadastro de setores é o de hoje.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CAMINHO = ROOT / "data" / "oos_rota_valor_20_b3.json"
ROTA_INTEIRA = "rota_valor_inteira"
#: Arquivo que diz: as rodadas desta pasta são de uma medição que a guarda aceitou.
MARCA_DO_CACHE = "conferida"


#: Por que esta é a carteira da aba. A de ``comparar_estrategias_b3`` fala da
#: rota inteira, que passa nos três testes; a de 20 empresas não passa em um.
DECISAO = {
    "padrao": "rota_valor",
    "em": "2026-12-30",
    "motivo": ("o usuário pediu uma carteira só, a rota de valor com até 20 empresas, "
               "que é o tamanho usado no estudo da divisão 30/20/40/10; ela rende perto "
               "da rota inteira e tem uma queda de renda a mais"),
}


def volumes_e_parados(mensal, safra: int) -> tuple[dict[str, float], set[str]]:
    """Volume diário típico e papéis parados, como a tela os veria em 1º de abril.

    ``mensal`` é a série do app (``ticker``, ``mes``, ``financeiro``): o armazém
    guarda uma barra por mês, então contar pregões marcava todo papel como
    parado. A conta do volume é a de ``core.b3_geracao_carga._load_adtv``
    (mediana dos últimos 6 meses ÷ 21), só com meses anteriores a abril.
    """
    from datetime import date

    import pandas as pd

    from core.b3_geracao_carga import _PREGOES_MES
    from core.b3_universo_pit import parados_em

    abril = date(int(safra), 4, 1)
    mes = pd.to_datetime(mensal["mes"]).dt.date
    janela = mensal[(mes < abril) & (mes >= date(int(safra) - 1, 10, 1))]
    mediana = pd.to_numeric(janela["financeiro"], errors="coerce").groupby(
        janela["ticker"]).median() / _PREGOES_MES
    return ({str(t): float(v) for t, v in mediana.items() if v > 0},
            parados_em(mensal, abril))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="mede e imprime sem gravar")
    ap.add_argument("--cache-dir", type=Path, default=None,
                    help="pasta das rodadas; cada versão da base tem a sua subpasta")
    args = ap.parse_args()

    from core.base_validada.desvio import desviado
    from core.base_validada.versao import LeitorBase

    with LeitorBase() as leitor:
        # `core.b3_db` tem ordem própria de endereços e iria à nuvem (setores e
        # Selic mensal), que não tem a versão congelada. Vale só neste processo.
        os.environ["SUPABASE_DB_URL_B3"] = leitor.engine.url.render_as_string(
            hide_password=False)
        with desviado(leitor, externas=externas_do_corte(leitor.data_corte)):
            pasta = cache_da_versao(args.cache_dir, leitor.versao)
            abrir_cache(pasta)
            texto = _medir(leitor, pasta)
        # Só aqui: uma consulta recusada que o código da aba engoliu aparece
        # quando o desvio fecha, e o que ela contaminou não pode ficar gravado.
        fechar_cache(pasta)
    if not args.dry_run:
        CAMINHO.write_text(texto + "\n", encoding="utf-8")
        print(f"gravado em {CAMINHO}")
    return 0


def externas_do_corte(corte) -> dict[str, str]:
    """O que a régua lê e a versão não tem.

    Respostas da brapi (proventos): só as coletadas até o corte da versão. A
    tabela do armazém recebe respostas novas e guarda as antigas, então o mesmo
    corte devolve as mesmas linhas. Cotação ao vivo: a versão a deixa fora de
    propósito, e aqui ela é lida vazia, para o preço de hoje não entrar.
    """
    return {"market.brapi_raw_payloads":
            f"fetched_at < DATE '{corte + timedelta(days=1):%Y-%m-%d}'",
            "market.b3_cotacao_atual": "FALSE"}


def cache_da_versao(cache_dir: Path | None, versao: str) -> Path | None:
    """A pasta de cache desta versão da base.

    A leitura do pickle não passa pelo desvio das consultas e aceita cache sem
    selo. Numa pasta comum, a rodada da base viva sairia carimbada como desta
    versão; numa pasta por versão, só entra o que foi montado lendo dela.
    """
    return None if cache_dir is None else Path(cache_dir) / versao


def abrir_cache(pasta: Path | None) -> None:
    """Joga fora as rodadas que nenhuma medição aceita conferiu, e tira a marca:
    ela só volta em ``fechar_cache``, se esta medição também for aceita."""
    if pasta is None:
        return
    marca = pasta / MARCA_DO_CACHE
    if not marca.exists():
        for arquivo in pasta.glob("oos_*.pkl*"):
            arquivo.unlink()
    marca.unlink(missing_ok=True)


def fechar_cache(pasta: Path | None) -> None:
    """Marca como conferidas as rodadas de uma medição que a guarda aceitou."""
    if pasta is not None and pasta.is_dir():
        (pasta / MARCA_DO_CACHE).touch()


def carteira_da_safra(quadro, selic: float, safra: int, volumes, parados,
                      setores) -> tuple[list[str], list[str]]:
    """As empresas do abril, na ordem da tela, e quais entraram pela regra das
    financeiras. A rota vazia não encerra a conta: banco elegível ainda entra."""
    import core.b3_lista_estudo as le
    import core.b3_value_route as rota

    if quadro.empty:
        return [], []
    estado = {"tabela": rota.rank_value_opportunities(quadro, selic=selic), "safra": safra}
    estudo = le.estado_do_estudo(estado, volumes, parados, setores) or {}
    return list(estudo.get("ordem") or []), list(estudo.get("financeiras") or [])


def cadastro_de_setores():
    """O cadastro que a tela usa, em que PN e Unit herdam o setor da ON.

    ``core.b3_db`` lê a tabela crua, que só tem a ON de vários bancos: a carteira
    medida ficaria com ITUB3 onde a tela põe ITUB4, ou sem o banco. A tela aceita
    essa tabela como reserva; aqui ela é recusada.
    """
    from core.b3_data import load_setores

    setores = load_setores()
    if setores.empty or setores.attrs.get("fallback_legado"):
        raise RuntimeError("o cadastro de setores da tela não abriu: a medição sairia "
                           "com outra carteira")
    return setores


def _medir(leitor, pasta: Path | None) -> str:
    """O texto do arquivo de medição. Quem grava é ``main``, com a guarda fechada."""
    import core.b3_comparacao_estrategias as ce
    import core.b3_troca_codigo as _troca
    from core.b3_geracao_carga import _load_volume_mensal_historico
    from core.b3_methodology import SCORE_VERSION
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION
    from core.empresas_b3_setores import so_acoes
    from scripts.comparar_estrategias_b3 import (
        CAMINHO as COMPARACAO,
    )
    from scripts.comparar_estrategias_b3 import (
        pontas_de_preco,
    )
    from scripts.medir_estrategias_fundamentalistas_b3 import (
        diferenca_pareada,
        fonte_dos_precos_da_aba,
        montar_recorte,
        selic_ate,
    )

    rc = montar_recorte(pasta)
    fe, oos, prep = rc["fe"], rc["oos"], rc["prep"]
    por_ano = {int(p["safra"]): p for p in rc["por_safra"]}
    contexto, _ = rc["M"]._segmentos_por_safra(
        *prep["rodada"], prep["cost_cfg"], prep["hoje"])
    selic_macro = contexto["selic_macro"]
    setores = cadastro_de_setores()

    universo = {str(t).upper() for p in por_ano.values() for t in p["universo"]}
    trocas = tuple(sorted(_troca.deduplicar_por_empresa(so_acoes(setores))[1].items()))
    mensal = _load_volume_mensal_historico(min(por_ano) - 1, trocas=trocas)

    inteira, vinte, financeiras = {}, {}, {}
    for s, p in por_ano.items():
        inteira[s] = list(rc["escolhas"][fe.ROTA_VALOR](p))
        quadro = fe._do_universo(p["df_pit"], p["universo"])
        selic = selic_ate(selic_macro, s - 1)
        selic = float(contexto["taxa_selic_aa"]) if selic is None else selic
        volumes, parados = volumes_e_parados(mensal, s)
        vinte[s], financeiras[s] = carteira_da_safra(
            quadro, selic, s, volumes, parados, setores)
        print(f"{s}: rota {len(inteira[s])} -> {len(vinte[s])} "
              f"financeiras={financeiras[s]}", flush=True)

    memo: dict = {}
    medidos = {rot: rc["medir"](lambda p, c=comp: c[int(p["safra"])], memo)
               for rot, comp in ((fe.ROTA_VALOR, vinte), (ROTA_INTEIRA, inteira))}
    comps = {fe.ROTA_VALOR: vinte, ROTA_INTEIRA: inteira}

    base_ew = {int(t["safra"]): float(t["equal_weight"])
               for t in medidos[ROTA_INTEIRA]["safras"]}
    safras = sorted(base_ew)
    info: dict = {}
    todos = universo | {t for c in comps.values() for v in c.values() for t in v}
    rend = pontas_de_preco(todos, safras, info)
    rend_por_safra = {s: {tk: v for (tk, ss), v in rend.items() if ss == s} for s in safras}

    linhas_ew, cob_ew = [], {}
    for s in safras:
        nomes = {str(t).upper(): 1.0 for t in por_ano[s]["universo"]}
        linha = ce.linha_de_renda(s, nomes, rend_por_safra[s], liquido=base_ew[s])
        cob_ew[str(s)] = linha.pop("cobertura")
        linhas_ew.append(linha)
    renda_ew = ce.trajetoria_de_renda(linhas_ew)

    tabela = {}
    for rot, m in medidos.items():
        linhas, cob, n_nomes = [], {}, {}
        for t in m["safras"]:
            s = int(t["safra"])
            if s not in base_ew or t.get("liquido") is None:
                continue
            nomes = comps[rot].get(s, [])
            if t.get("caixa"):
                linha = ce.linha_de_caixa(s, liquido=t["liquido"], bruto=t.get("bruto"))
                nomes = []
            else:
                linha = ce.linha_de_renda(s, {x: 1.0 / len(nomes) for x in nomes},
                                          rend_por_safra[s], liquido=t["liquido"],
                                          bruto=t.get("bruto"))
            cob[str(s)] = linha.pop("cobertura")
            n_nomes[str(s)] = len(nomes)
            linhas.append(linha)
        renda = ce.trajetoria_de_renda(linhas)
        tabela[rot] = {
            "vs_equal_weight": m["vs_equal_weight"],
            "com_ir_vs_equal_weight": m.get("com_ir_vs_equal_weight"),
            "giro_medio_anual": m.get("giro_medio_anual"),
            "renda": renda, "cobertura_do_rendimento": cob, "nomes_por_safra": n_nomes,
            "decisao": ce.decidir_padrao(m["vs_equal_weight"], renda, renda_ew),
        }
        vs = m["vs_equal_weight"]
        print(f"{rot}: media={vs['media']:+.4f} ic95={vs['ic95']} "
              f"sem_melhor={vs['media_sem_melhor_safra']:+.4f} "
              f"ir={(m.get('com_ir_vs_equal_weight') or {}).get('media')} "
              f"renda_aa={renda['crescimento_renda_aa']} quedas={renda['quedas_de_renda']} "
              f"cap={renda['capital_final']} renda_tot={renda['renda_total']} "
              f"falhou={tabela[rot]['decisao']['falhou']}", flush=True)
    par = diferenca_pareada(medidos[ROTA_INTEIRA]["safras"],
                            medidos[fe.ROTA_VALOR]["safras"], "liquido")
    tabela[fe.ROTA_VALOR]["vs_rota_inteira"] = {**oos.resumir(par, "dif"), "safras": par}
    print("20 menos inteira:", oos.resumir(par, "dif"))
    print("pesos iguais:", {k: renda_ew.get(k) for k in (
        "crescimento_renda_aa", "quedas_de_renda", "capital_final", "renda_total")})

    gravada = json.loads(COMPARACAO.read_text(encoding="utf-8"))
    saida = {
        "versao_regua": ce.VERSAO, "versao_metodologia": SCORE_VERSION,
        "versao_presets": PRESETS_VERSION,
        "medido_em": datetime.now().isoformat(timespec="seconds"),
        "perfil": rc["nome"], "safras": safras,
        "janela": f"abril/{min(safras)} a março/{max(safras) + 1}",
        "composicao": ("rota de valor limitada às 20 primeiras empresas, uma classe de cada "
                       "(a mais negociada), partes iguais, com bancos, seguradoras e holdings "
                       "pela regra de core.b3_lista_estudo"),
        "financeiras_por_safra": {str(s): v for s, v in financeiras.items() if v},
        "regra": gravada["regra"],
        "base": leitor.carimbo(),
        "fora_da_base": leitor.externas_lidas,
        "fonte": {**fonte_dos_precos_da_aba(rc["precos"]), **info},
        "pesos_iguais": {"renda": renda_ew, "cobertura_do_rendimento": cob_ew},
        "estrategias": tabela,
        "decisao_do_usuario": DECISAO,
        "limites": [
            "nove safras, todas já vistas em estudos anteriores",
            "pesos iguais (referência) é bruto de custo: viés contra a carteira",
            "o cadastro de setores é o de hoje",
            "o volume que escolhe a classe é a mediana dos seis meses antes de cada abril",
        ],
    }
    return json.dumps(saida, indent=2, ensure_ascii=False, default=str)


if __name__ == "__main__":
    raise SystemExit(main())
