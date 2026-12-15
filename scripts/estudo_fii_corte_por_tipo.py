"""Estudo FII: o score corta os piores quando o corte é dentro do tipo? (H5b FII)

O ``type_score`` é calculado dentro de cada tipo de fundo, então notas de
tipos diferentes não estão na mesma escala. A H5 cortou no universo todo e
não passou; a H5b corta dentro do tipo. Protocolo no cofre, escrito antes
de medir.

Pergunta: tirar, em cada mês, os piores pelo ``type_score`` dentro de cada
tipo -- somando o mesmo número de fundos que o corte global de 20% tira -- e
pôr peso igual no resto (CT20) rende mais, contra o CDI, que peso igual em
todos os elegíveis (EW)?

Quantos saem de cada tipo: k = floor(0,2·N), repartido pelo maior resto
sobre 0,2·n_tipo, empate pelo nome do tipo; nenhum tipo perde todos os
fundos (teto n_tipo − 1). Dado, custo, IR, A-118 e corte de meses: os mesmos
de ``estudo_fii_corte_score``, com o mesmo coletor.

Critério (as três condições):

1. IC90 da diferença de Sortino CT20 − EW acima de zero (bootstrap
   estacionário pareado, bloco médio 6);
2. mesmo sinal positivo nas duas metades do período;
3. CT20 acima do p90 de cortes sorteados dentro do tipo, com a mesma
   repartição (o placebo separa o efeito do score do efeito da mistura).

Informativo: CT10, CT40, CT20 − C20 global e CT20 contra o XFIX11.

Uso::

    python scripts/estudo_fii_corte_por_tipo.py [--sorteios 500] [--cache arquivo.pkl]
"""
from __future__ import annotations

import argparse
import pickle
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from core.risco_ajustado_cdi import (  # noqa: E402
    bootstrap_estacionario,
    sharpe,
    sortino,
)
from scripts.estudo_fii_contra_ifix import (  # noqa: E402
    _linha,
    diferenca_media,
    retorno_por_periodo,
)
from scripts.estudo_fii_corte_score import (  # noqa: E402
    CORTE_PRINCIPAL,
    CORTES_INFORMATIVOS,
    INTERVALO_MAX_DIAS,
    MIN_ELEGIVEIS,
    SEMENTE,
    _coletar,
    _finito,
    _sortino_contra_cdi,
    corte_pelo_score,
    metades,
    percentil_no_sorteio,
    quantos_cortar,
    simular,
)

SEM_TIPO = "(sem tipo)"


# ── regras puras ────────────────────────────────────────────────────────────

def _grupos(tickers: Sequence[str], tipos: Mapping[str, str]) -> dict[str, list[str]]:
    grupos: dict[str, list[str]] = {}
    for t in sorted(str(x) for x in tickers):
        grupos.setdefault(str(tipos.get(t) or SEM_TIPO), []).append(t)
    return grupos


def repartir_corte(contagens: Mapping[str, int], fracao: float) -> dict[str, int]:
    """Quantos fundos saem de cada tipo, somando ``floor(fracao × N)``.

    Cada tipo recebe primeiro ``floor(fracao × n_tipo)``; o que falta vai, um
    a um, ao tipo com o maior resto ainda não atendido (empate pelo nome).
    Nenhum tipo perde todos os fundos: o teto é ``n_tipo − 1``. Se os tetos
    não comportam o total, corta-se menos -- nunca um tipo inteiro.
    """
    contagens = {str(k): int(v) for k, v in contagens.items() if int(v) > 0}
    total = quantos_cortar(sum(contagens.values()), fracao)
    teto = {k: n - 1 for k, n in contagens.items()}
    cota = {k: float(fracao) * n for k, n in contagens.items()}
    corte = {k: min(int(np.floor(cota[k] + 1e-9)), teto[k]) for k in contagens}
    falta = total - sum(corte.values())
    while falta > 0:
        candidatos = [k for k in contagens if corte[k] < teto[k]]
        if not candidatos:
            break
        # resto arredondado: 0,2 × 7 = 1,4000000000000001 não pode vencer um empate
        escolhido = min(candidatos, key=lambda k: (-round(cota[k] - corte[k], 9), k))
        corte[escolhido] += 1
        falta -= 1
    return corte


def corte_dentro_do_tipo(scores: Mapping[str, float], tipos: Mapping[str, str],
                         fracao: float) -> list[str]:
    """Tira, em cada tipo, os de pior score na quantidade de ``repartir_corte``.

    Mesma ordem de ``corte_pelo_score``: score ausente conta como o pior e
    empate decide pelo ticker. Fundo sem tipo forma um grupo próprio.
    """
    grupos = _grupos(list(scores), tipos)
    cortes = repartir_corte({k: len(v) for k, v in grupos.items()}, fracao)
    ficam: list[str] = []
    for tipo, membros in grupos.items():
        n = len(membros)
        fracao_local = cortes[tipo] / n
        sub = {t: scores[t] for t in membros}
        mantidos = corte_pelo_score(sub, fracao_local)
        # floor(k/n · n) pode perder 1 por arredondamento: confere o tamanho
        if len(mantidos) != n - cortes[tipo]:
            raise AssertionError(f"corte do tipo {tipo} saiu com tamanho errado")
        ficam.extend(mantidos)
    return sorted(ficam)


def corte_sorteado_no_tipo(tickers: Sequence[str], tipos: Mapping[str, str],
                           fracao: float, rng: np.random.Generator) -> list[str]:
    """Placebo: mesma repartição por tipo, fundos escolhidos ao acaso."""
    grupos = _grupos(tickers, tipos)
    cortes = repartir_corte({k: len(v) for k, v in grupos.items()}, fracao)
    ficam: list[str] = []
    for tipo in sorted(grupos):
        membros = grupos[tipo]
        k = cortes[tipo]
        fora = (set(rng.choice(len(membros), size=k, replace=False).tolist())
                if k else set())
        ficam.extend(t for i, t in enumerate(membros) if i not in fora)
    return sorted(ficam)


# ── medição ─────────────────────────────────────────────────────────────────

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sorteios", type=int, default=500)
    ap.add_argument("--reamostras", type=int, default=3000)
    ap.add_argument("--cache", type=Path, help="pickle local do dado coletado (fora do repo)")
    args = ap.parse_args(argv)

    if args.cache and args.cache.exists():
        dado = pickle.loads(args.cache.read_bytes())
    else:
        dado = _coletar()
        if args.cache:
            args.cache.write_bytes(pickle.dumps(dado))
    if "tipos" not in dado:
        raise SystemExit("cache sem o tipo dos fundos: apague-o e colete de novo.")
    eleg, tipos = dado["elegiveis"], dado["tipos"]
    total, preco = dado["total"], dado["preco"]
    meses = [d for d in sorted(eleg) if len(eleg[d]) >= MIN_ELEGIVEIS]
    print(f"meses medidos: {len(meses)} ({meses[0].date()} a {meses[-1].date()}); "
          f"fora por menos de {MIN_ELEGIVEIS} elegíveis: {len(eleg) - len(meses)}")
    sem_tipo = sum(1 for d in meses for t in eleg[d] if not tipos[d].get(t))
    sem_score = sum(1 for d in meses for v in eleg[d].values() if _finito(v) is None)
    n_tipos = [len(_grupos(list(eleg[d]), tipos[d])) for d in meses]
    print(f"tipos por mês: mediana {int(np.median(n_tipos))}, mín {min(n_tipos)}, "
          f"máx {max(n_tipos)}; elegível sem tipo: {sem_tipo}; sem score: {sem_score}")
    falta = [quantos_cortar(len(eleg[d]), CORTE_PRINCIPAL)
             - sum(repartir_corte({k: len(v) for k, v in _grupos(list(eleg[d]),
                                                                  tipos[d]).items()},
                                  CORTE_PRINCIPAL).values())
             for d in meses]
    print(f"meses em que o teto por tipo cortou menos que o global: "
          f"{sum(1 for f in falta if f > 0)}")

    def braco_tipo(fracao: float):
        return simular([(d, corte_dentro_do_tipo(eleg[d], tipos[d], fracao)) for d in meses],
                       total, preco)

    ew = simular([(d, corte_pelo_score(eleg[d], 0.0)) for d in meses], total, preco)
    bracos = {"CT20": braco_tipo(CORTE_PRINCIPAL)}
    for f in CORTES_INFORMATIVOS:
        bracos[f"CT{int(round(100 * f))}"] = braco_tipo(f)
    bracos["C20"] = simular([(d, corte_pelo_score(eleg[d], CORTE_PRINCIPAL)) for d in meses],
                            total, preco)
    print(f"giro médio: EW {ew['giro'].iloc[1:].mean():.3f} | "
          + " | ".join(f"{k} {v['giro'].iloc[1:].mean():.3f}" for k, v in bracos.items()))

    # 1) Sortino contra o CDI, IC90 da diferença
    excessos, _cdi = _sortino_contra_cdi({"EW": ew["liquido"],
                                          **{k: v["liquido"] for k, v in bracos.items()}})
    print(f"\nperíodos com CDI do mês inteiro: {len(excessos['EW'])}")
    for nome, e in excessos.items():
        so = bootstrap_estacionario(sortino, e.values, reamostras=args.reamostras, nivel=0.90)
        sh = bootstrap_estacionario(sharpe, e.values, reamostras=args.reamostras, nivel=0.90)
        print(f"{nome:>4}: Sortino {so.estimativa:+.3f} IC90 [{so.inferior:+.3f}; "
              f"{so.superior:+.3f}] | Sharpe {sh.estimativa:+.3f}")
    resultado = {}
    pares = [(n, "EW") for n in bracos if n != "C20"] + [("CT20", "C20")]
    for nome, base in pares:
        d = bootstrap_estacionario(lambda a, b: sortino(a) - sortino(b),
                                   excessos[nome].values, excessos[base].values,
                                   reamostras=args.reamostras, nivel=0.90)
        resultado[(nome, base)] = d
        print(f"  Sortino {nome} - {base}: {d.estimativa:+.3f} IC90 [{d.inferior:+.3f}; "
              f"{d.superior:+.3f}] P(<=0) {d.prob_menor_ou_igual_zero:.3f}")
        print("  " + _linha(f"líquido {nome} - {base} (média mensal)",
                            diferenca_media(bracos[nome]["liquido"],
                                            (ew if base == "EW" else bracos[base])["liquido"],
                                            reamostras=args.reamostras)))

    # 2) duas metades
    print("\nmetades (Sortino contra o CDI):")
    sinais = []
    for rotulo, idx in zip(("1ª", "2ª"), metades(excessos["EW"].index)):
        a = sortino(excessos["CT20"].loc[idx].values)
        b = sortino(excessos["EW"].loc[idx].values)
        sinais.append(np.sign(a - b))
        print(f"  {rotulo} metade ({idx[0].date()} a {idx[-1].date()}): "
              f"CT20 {a:+.3f} | EW {b:+.3f} | diferença {a - b:+.3f}")

    # 3) cortes sorteados dentro do tipo, mesma repartição
    obs = float((bracos["CT20"]["liquido"] - ew["liquido"]).mean())
    rng = np.random.default_rng(SEMENTE)
    sorteados = []
    for _ in range(int(args.sorteios)):
        sim = simular([(d, corte_sorteado_no_tipo(list(eleg[d]), tipos[d],
                                                  CORTE_PRINCIPAL, rng)) for d in meses],
                      total, preco)
        sorteados.append(float((sim["liquido"] - ew["liquido"]).mean()))
    pct = percentil_no_sorteio(obs, sorteados)
    print(f"\ncorte sorteado no tipo ({len(sorteados)}x): CT20 - EW observado "
          f"{100 * obs:+.3f} p.p./mês; sorteio mediana {100 * np.median(sorteados):+.3f}, "
          f"p90 {100 * np.quantile(sorteados, 0.9):+.3f}; percentil do CT20 {pct:.1f}")

    # informativo: contra o XFIX11
    xfix = retorno_por_periodo(dado["xfix"], list(ew.index),
                               intervalo_max_dias=INTERVALO_MAX_DIAS)
    print("\ninformativo, contra o XFIX11 (janela comum):")
    print("  " + _linha("líquido CT20 - XFIX11", diferenca_media(
        bracos["CT20"]["liquido"], xfix, reamostras=args.reamostras)))

    d20 = resultado[("CT20", "EW")]
    passa = [d20.inferior > 0, len(set(sinais)) == 1 and sinais[0] > 0, pct > 90.0]
    print(f"\ncondições: IC90 acima de zero {passa[0]} | metades no mesmo sinal positivo "
          f"{passa[1]} | acima do p90 do sorteio {passa[2]}")
    print("VEREDITO:", "PASSA" if all(passa) else "NÃO PASSA")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
