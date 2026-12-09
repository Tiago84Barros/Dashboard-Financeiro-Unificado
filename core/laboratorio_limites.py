"""Limites do que a amostra permite concluir (laboratório de hipóteses).

Ferramentas do estatístico do laboratório (``docs/laboratorio_hipoteses.md``).
Elas não procuram estratégia: dizem até onde o dado deixa ir antes de qualquer
hipótese ser testada, e onde fica um resultado depois de medido.

- **Resolução** (``efeito_minimo_detectavel``): o menor excesso médio por
  safra que a amostra consegue separar de zero, com o nível e o poder dados.
  Abaixo dele, "não passou" quer dizer "não dá para saber", não "não existe".
- **Barra do acaso** (``maximo_esperado_do_acaso``): quanto a melhor de N
  variantes sem nenhum efeito real rende em média, só por sorte. Toda
  variante escolhida entre N tentativas precisa passar dessa barra.
- **Teto** (``teto_do_oraculo``): o que a seleção renderia com o futuro na
  mão, escolhendo os k melhores fundos de cada safra. Nenhum método chega lá;
  é a escala do que existe para capturar.
- **Chão** (``acaso_por_sorteio``): a distribuição de carteiras de k fundos
  sorteados. Uma estratégia que não sai do miolo dela não mostrou habilidade.

Tudo recebe números já medidos (excessos por safra, retornos por fundo) e não
lê banco: o laboratório mede no armazém e passa o resultado para cá.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping

import numpy as np
from scipy import stats

#: Constante de Euler-Mascheroni, da aproximação do máximo de N normais.
EULER_GAMMA = 0.5772156649015329


def _amostra(valores: Iterable[float] | None) -> np.ndarray:
    """Valores finitos como vetor; ausente, NaN e infinito ficam fora."""
    out = []
    # ``is None`` explícito: array e Series não têm valor de verdade único.
    for v in ([] if valores is None else valores):
        try:
            x = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(x):
            out.append(x)
    return np.asarray(out, dtype=float)


def _finito_nao_negativo(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v >= 0 else None


def efeito_minimo_detectavel(desvio: float, n: int, alfa: float = 0.05,
                             poder: float = 0.8) -> float | None:
    """Menor excesso médio que ``n`` safras separam de zero.

    Teste t bicaudal de uma amostra: ``(t(1-alfa/2) + t(poder)) * desvio /
    sqrt(n)``, com ``n - 1`` graus de liberdade. ``desvio`` é o desvio-padrão
    do excesso por safra. Devolve ``None`` com menos de 2 safras ou desvio
    inválido: sem amostra não há resolução para afirmar.
    """
    d = _finito_nao_negativo(desvio)
    if d is None or n is None or int(n) < 2 or not (0 < alfa < 1) or not (0 < poder < 1):
        return None
    gl = int(n) - 1
    return float((stats.t.ppf(1 - alfa / 2, gl) + stats.t.ppf(poder, gl)) * d / math.sqrt(n))


def safras_necessarias(efeito: float, desvio: float, alfa: float = 0.05,
                       poder: float = 0.8, n_max: int = 1000) -> int | None:
    """Quantas safras seriam precisas para detectar ``efeito``.

    O menor ``n`` cujo efeito mínimo detectável não passa de ``|efeito|``.
    ``None`` se o efeito é zero ou inválido, ou se nem ``n_max`` basta.
    """
    try:
        alvo = abs(float(efeito))
    except (TypeError, ValueError):
        return None
    d = _finito_nao_negativo(desvio)
    if not math.isfinite(alvo) or alvo == 0 or d is None:
        return None
    if d == 0:
        return 2
    for n in range(2, int(n_max) + 1):
        mde = efeito_minimo_detectavel(d, n, alfa, poder)
        if mde is not None and mde <= alvo:
            return n
    return None


def maximo_esperado_do_acaso(n_variantes: int, erro_padrao: float) -> float | None:
    """Média do melhor de ``n_variantes`` resultados que são só ruído.

    Aproximação do máximo esperado de N normais independentes (a mesma do
    "deflated Sharpe ratio", Bailey e López de Prado, 2014):
    ``((1-γ)·Φ⁻¹(1-1/N) + γ·Φ⁻¹(1-1/(N·e))) · erro_padrao``.

    Variantes medidas no mesmo dado são correlacionadas, então N é o teto do
    número efetivo de tentativas: passar o N bruto deixa a barra do lado
    conservador. Uma variante só (ou nenhuma) não tem barra: devolve 0.
    """
    ep = _finito_nao_negativo(erro_padrao)
    if ep is None or n_variantes is None:
        return None
    n = int(n_variantes)
    if n <= 1:
        return 0.0
    z = ((1 - EULER_GAMMA) * stats.norm.ppf(1 - 1 / n)
         + EULER_GAMMA * stats.norm.ppf(1 - 1 / (n * math.e)))
    return float(z * ep)


def quadro_de_limites(excessos: Iterable[float], n_variantes: int = 1,
                      alfa: float = 0.05, poder: float = 0.8) -> dict:
    """Resumo do que uma série de excessos por safra permite afirmar.

    ``excessos`` são os excessos da estratégia sobre a referência, um por
    safra contada. ``n_variantes`` é quantas variantes foram medidas no mesmo
    dado até escolher esta (o registro de hipóteses conta).
    """
    x = _amostra(excessos)
    n = int(x.size)
    out: dict = {"n": n, "n_variantes": int(n_variantes), "alfa": alfa, "poder": poder}
    if n < 2:
        out.update({"status": "sem_amostra", "media": float(x.mean()) if n else None})
        return out
    media = float(x.mean())
    desvio = float(x.std(ddof=1))
    ep = desvio / math.sqrt(n)
    t = float(stats.t.ppf(1 - alfa / 2, n - 1))
    barra = maximo_esperado_do_acaso(n_variantes, ep)
    out.update({
        "status": "ok",
        "media": media,
        "desvio": desvio,
        "erro_padrao": ep,
        "ic": [media - t * ep, media + t * ep],
        "efeito_minimo_detectavel": efeito_minimo_detectavel(desvio, n, alfa, poder),
        "barra_do_acaso": barra,
        "acima_da_barra": bool(barra is not None and media > barra),
        "safras_para_detectar_a_media": safras_necessarias(media, desvio, alfa, poder),
    })
    return out


def _ref_finita(referencia: Mapping | None, safra: int) -> float | None:
    """Retorno da referência na safra, ou ``None`` se ausente ou não finito."""
    if referencia is None:
        return None
    try:
        v = float(referencia.get(safra))
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _por_safra(retornos_por_safra: Mapping) -> dict[int, np.ndarray]:
    out: dict[int, np.ndarray] = {}
    for safra, rets in ({} if retornos_por_safra is None else retornos_por_safra).items():
        valores = rets.values() if isinstance(rets, Mapping) else rets
        out[int(safra)] = _amostra(valores)
    return out


def _k_da_safra(k, safra: int) -> int:
    """Tamanho da carteira na safra: ``k`` fixo ou ``{safra: k}``.

    Safra ausente do mapa tem tamanho 0 e fica fora, como a que tem menos
    fundos que ``k``.
    """
    if isinstance(k, Mapping):
        v = k.get(safra)
        try:
            return int(v) if v is not None else 0
        except (TypeError, ValueError):
            return 0
    return int(k)


def _k_saida(k):
    return {int(s): int(v) for s, v in k.items()} if isinstance(k, Mapping) else int(k)


def teto_do_oraculo(retornos_por_safra: Mapping, k: int | Mapping,
                    referencia: Mapping | None = None) -> dict:
    """O que os ``k`` melhores fundos de cada safra renderiam, olhando o futuro.

    ``retornos_por_safra``: ``{safra: {fundo: retorno da safra}}`` (ou uma
    lista de retornos), com os fundos que a regra deixaria escolher.
    ``referencia``: ``{safra: retorno}`` do índice, para o excesso. Safra com
    menos de ``k`` fundos fica marcada como insuficiente e fora da média.
    ``k`` pode ser um mapa ``{safra: k}``, para uma estratégia cujo número de
    nomes muda de safra para safra.
    """
    linhas = []
    for safra, rets in sorted(_por_safra(retornos_por_safra).items()):
        ref = _ref_finita(referencia, safra)
        ks = _k_da_safra(k, safra)
        if ks < 1 or rets.size < ks:
            linhas.append({"safra": safra, "n_fundos": int(rets.size), "insuficiente": True})
            continue
        teto = float(np.sort(rets)[-ks:].mean())
        linhas.append({"safra": safra, "n_fundos": int(rets.size), "insuficiente": False,
                       "teto": teto, "referencia": ref,
                       "excesso": None if ref is None else teto - ref})
    validas = [li for li in linhas if not li["insuficiente"]]
    excessos = [li["excesso"] for li in validas if li["excesso"] is not None]
    return {"k": _k_saida(k), "safras": linhas, "n": len(validas),
            "media_teto": float(np.mean([li["teto"] for li in validas])) if validas else None,
            "media_excesso": float(np.mean(excessos)) if excessos else None}


def acaso_por_sorteio(retornos_por_safra: Mapping, k: int | Mapping,
                      n_sorteios: int = 10_000,
                      semente: int = 0, referencia: Mapping | None = None,
                      estrategia: float | None = None) -> dict:
    """Distribuição da média por safra de carteiras de ``k`` fundos sorteados.

    Cada sorteio escolhe ``k`` fundos sem reposição em cada safra, com pesos
    iguais, e tira a média das safras (menos a referência, se dada). Safra com
    menos de ``k`` fundos fica fora. ``estrategia`` é a média da estratégia na
    mesma escala; devolve em que percentil dos sorteios ela cai.

    Com ``referencia``, safra sem retorno finito da referência fica fora e
    vai listada em ``safras_sem_referencia``: excesso não se mistura com
    retorno absoluto. ``estrategia`` tem de ser a média nas mesmas safras.

    ``k`` pode ser um mapa ``{safra: k}``: cada safra sorteia o número de nomes
    que a estratégia teve nela. Safra fora do mapa fica fora.
    """
    rng = np.random.default_rng(semente)
    safras = {s: r for s, r in _por_safra(retornos_por_safra).items()
              if 1 <= _k_da_safra(k, s) <= r.size}
    sem_ref: list[int] = []
    if referencia is not None:
        sem_ref = sorted(s for s in safras if _ref_finita(referencia, s) is None)
        safras = {s: r for s, r in safras.items() if s not in sem_ref}
    if not safras or n_sorteios < 1:
        return {"k": _k_saida(k), "n_safras": 0, "status": "sem_amostra",
                "safras_sem_referencia": sem_ref}
    total = np.zeros(int(n_sorteios))
    for safra, rets in safras.items():
        ref = 0.0 if referencia is None else _ref_finita(referencia, safra)
        idx = np.argsort(rng.random((int(n_sorteios), rets.size)), axis=1)[:, :_k_da_safra(k, safra)]
        total += rets[idx].mean(axis=1) - ref
    medias = total / len(safras)
    out = {"k": _k_saida(k), "n_safras": len(safras), "status": "ok",
           "safras_sem_referencia": sem_ref,
           "p5": float(np.quantile(medias, 0.05)),
           "p50": float(np.quantile(medias, 0.50)),
           "p95": float(np.quantile(medias, 0.95))}
    if estrategia is not None and math.isfinite(float(estrategia)):
        out["percentil_estrategia"] = float((medias < float(estrategia)).mean() * 100)
    return out
