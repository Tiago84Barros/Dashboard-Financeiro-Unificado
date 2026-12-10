"""Regras da aba "IPCA Pessoal v2" compartilhadas pela tela Streamlit e pela API web.

Sem Streamlit. A tela (``views/controle_ipca_pessoal_v2.py``) e a API
(``api/controle_financeiro_payload.py``) chamam estas mesmas funções, para que o
número seja um só nos dois lados. A leitura da cesta aqui é só SELECT: nunca
``salvar`` nem ``reconciliar``.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Iterable, Sequence

from core.database import get_engine
from core.ipca_pessoal_v2.catalogo import (
    CatalogoIpca,
    ItemCatalogo,
    desserializar_catalogo,
)
from core.ipca_pessoal_v2.motor import ResultadoLaspeyres
from core.ipca_pessoal_v2.repositorio import (
    ArmazemLocalCriptografado,
    RepositorioSnapshotsIpca,
    RepositorioSnapshotsSqlAlchemy,
)
from core.ipca_pessoal_v2.snapshot import SnapshotPessoal

AVISO_BETA = (
    "⚠️ **Validação da reconstrução do IPCA por subitens pendente.** "
    "O motor v2 ainda não foi confrontado com o IPCA oficial em nível de subitens (377 folhas SIDRA). "
    "Os números abaixo baseiam-se em propriedades matemáticas e teste de identidade em grupos (9 grupos). "
    "Consulte a documentação para detalhes."
)

EXPLICACAO_3_DEGRAUS = """
**Como os números são calculados**

1. **IPCA oficial** — o índice geral publicado pelo IBGE (SIDRA tabela 7060, variável 63).
2. **Restrito ao seu subconjunto (pesos oficiais)** — usa apenas os subitens que você escolheu, mas com os pesos *oficiais* do IBGE renormalizados para somar 100%. Mostra o efeito da *composição* da cesta.
3. **Sua cesta (pesos pessoais)** — aplica as mesmas variações de preço do IBGE aos *seus* pesos informados (participação no orçamento mapeado). Mostra o efeito dos *pesos*.

**Regra de ouro:** gastar mais por comprar mais **não** vira inflação. As quantidades ficam fixas no mês-base; só o preço varia.

**Limitações conhecidas**
- **Viés de substituição** — tende a *superestimar* a variação do custo de vida (Laspeyres com quantidades fixas).
- **Qualidade e produtos novos** — não tratados.
- **Preços médios do IBGE** ≠ preços que você pagou.
- **Despesas fora do IPCA** e representatividade da cesta.
- **Validação em nível de subitem pendente** (badge β) — a identidade com o IPCA geral foi testada apenas em 9 grupos agregados.
"""

CAMINHO_CATALOGO = Path(__file__).resolve().parents[2] / "data" / "public" / "ipca_catalogo.json.gz"


def catalogo_publicado_estrito() -> CatalogoIpca:
    """Catálogo publicado em ``data/public``. Falta de arquivo ou arquivo ilegível levanta erro."""
    return desserializar_catalogo(CAMINHO_CATALOGO.read_bytes())


def serie_oficial(catalogo: CatalogoIpca, competencias: Iterable[date]) -> list[Fraction | None]:
    """IPCA oficial acumulado até cada mês de ``competencias`` (índice geral do catálogo).

    Mês sem índice geral ou sem variação anula o acumulado dali em diante (vira ``None``, não zero),
    como a regra antiga: o acumulado de uma janela com buraco não existe.
    """
    gerais: dict[date, ItemCatalogo] = {}
    for (comp, _cod), item in catalogo.itens.items():
        if item.nivel == "indice_geral":
            gerais.setdefault(comp, item)
    nivel: Fraction | None = Fraction(1)
    saida: list[Fraction | None] = []
    for comp in competencias:
        geral = gerais.get(comp)
        if nivel is None or geral is None or geral.variacao_pct is None:
            nivel = None
        else:
            nivel = nivel * (1 + Fraction(geral.variacao_pct) / 100)
        saida.append(None if nivel is None else nivel - 1)
    return saida


def acumulado_oficial(catalogo: CatalogoIpca, competencias: Sequence[date]) -> Fraction | None:
    """IPCA oficial acumulado nos mesmos meses da cesta; ``None`` se faltar algum mês ou a lista for vazia."""
    serie = serie_oficial(catalogo, competencias)
    return serie[-1] if serie else None


@dataclass(frozen=True)
class ResumoResultado:
    """O que a aba mostra de um cálculo: KPIs, a linha oficial e a janela do acumulado."""

    pessoal: Fraction | None
    oficial: Fraction | None
    diferenca: Fraction | None
    serie_oficial: tuple[Fraction | None, ...]
    inicio: date
    fim: date


def resumo_do_resultado(resultado: ResultadoLaspeyres, catalogo: CatalogoIpca) -> ResumoResultado:
    """KPIs e janela de um cálculo com pontos, sobre os MESMOS meses da cesta.

    A janela começa no primeiro mês que entra no acumulado (o início da vigência), e não no
    mês-base: o motor só acumula meses a partir de ``valid_from``. A linha oficial usa o
    catálogo inteiro (todos os meses publicados), como sempre fez a tela.
    """
    if not resultado.pontos:
        raise ValueError("Cálculo sem pontos não tem resumo.")
    meses = [p.competencia for p in resultado.pontos]
    oficiais = tuple(serie_oficial(catalogo, meses))
    pessoal = resultado.pontos[-1].acumulado
    oficial = oficiais[-1]
    diferenca = pessoal - oficial if pessoal is not None and oficial is not None else None
    return ResumoResultado(pessoal, oficial, diferenca, oficiais, meses[0], meses[-1])


def serie_variacoes(catalogo: CatalogoIpca) -> dict[tuple[date, str], Decimal]:
    """Variações oficiais do IBGE publicadas no próprio catálogo (só as que têm valor)."""
    return {chave: item.variacao_pct for chave, item in catalogo.itens.items() if item.variacao_pct is not None}


def catalogo_do_calculo(catalogo: CatalogoIpca, snapshot: SnapshotPessoal) -> CatalogoIpca | None:
    """Catálogo contra o qual a cesta pode ser calculada, ou ``None`` se ela refere outro catálogo.

    Se o IBGE publicou meses novos, o SHA do arquivo muda, mas o passado até a base da cesta
    continua idêntico: então vale o catálogo atual atestando o SHA da cesta.
    """
    calculo = catalogo
    if snapshot.catalogo_sha256 != catalogo.sha256 and (
        catalogo.sha256_ate(snapshot.base) == snapshot.catalogo_sha256
    ):
        calculo = catalogo.com_sha(snapshot.catalogo_sha256)
    return calculo if snapshot.catalogo_sha256 == calculo.sha256 else None


def cesta_mais_recente(cestas: Sequence[SnapshotPessoal]) -> SnapshotPessoal | None:
    """A última cesta guardada (desempate pelo SHA)."""
    return max(cestas, key=lambda c: (c.created_at, c.sha256)) if cestas else None


def cestas_do_dono_estrito(user_id: str) -> list[SnapshotPessoal]:
    """Cestas guardadas do dono. SÓ SELECT. Dono vazio ou banco fora levantam erro.

    Lê em modo estrito: a falha do banco remoto sobe mesmo com a chave Fernet configurada, em
    vez de cair para o cofre local (que costuma estar vazio). Assim "sem cesta" e "não consegui
    ler" nunca se confundem. Com o remoto lido, as cestas do cofre local entram na mesma união.
    """
    if not user_id:
        raise ValueError("Dono da cesta não configurado.")
    engine = get_engine()
    if engine is None:
        raise RuntimeError("Banco indisponível.")
    try:
        local = ArmazemLocalCriptografado()
    except RuntimeError:
        local = None  # chave Fernet ausente: só o remoto
    return list(RepositorioSnapshotsIpca(RepositorioSnapshotsSqlAlchemy(engine), local).listar(user_id, estrito=True))
