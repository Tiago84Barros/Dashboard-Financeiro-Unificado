"""Cesta do IPCA Pessoal v2 por grupo: o usuário marca os grupos que consome.

Sem Streamlit. O peso de cada grupo marcado vem dos gastos REAIS do usuário
(``public.transactions``, inclusive os do Open Finance), e não dos pesos do IBGE.
O IBGE só reparte o peso de cada grupo entre os subitens dele, para o motor
(Laspeyres, que trabalha em subitens) seguir intacto: o índice de cada grupo
fica igual ao do IBGE, e o que muda é quanto cada grupo pesa no seu bolso.

Regras de contagem (cada compra conta uma vez só):
- só saída de dinheiro (valor negativo, tipo despesa), no realizado;
- compra no cartão conta pela CONTA do tipo cartão, de qualquer origem; o
  "Pagamento de Cartão" que sai da conta corrente fica fora (a compra já conta);
- fatura com CSV e Open Finance no mesmo mês: vale só o CSV;
- investimento, transferência e "A revisar" ficam fora e voltam listados.

Janela padrão: os 12 meses fechados antes do mês corrente (``MESES_JANELA``).
Só leitura: nada é gravado aqui.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from core.categorias import normalizar
from core.ipca_grupos import INDICE_GERAL, grupo_da_categoria
from core.ipca_pessoal_v2 import criacao
from core.ipca_pessoal_v2.catalogo import CatalogoIpca
from core.ipca_pessoal_v2.snapshot import SnapshotPessoal
from core.previstos import sql_realizado

MESES_JANELA = 12
FONTE_PREFERIDA = "csv"
CATEGORIA_PAGAMENTO_CARTAO = "pagamento de cartao"
CATEGORIA_A_REVISAR = "a revisar"

MOTIVO_PAGAMENTO_CARTAO = "Pagamento de cartão (a compra já conta pelo cartão)"
MOTIVO_INVESTIMENTO = "Investimento ou transferência"
MOTIVO_A_REVISAR = "Ainda sem categoria (A revisar)"
MOTIVO_SEM_GRUPO = "Sem grupo do IPCA correspondente"

MSG_SEM_GRUPO = "Marque pelo menos um grupo."
MSG_GRUPO_INVALIDO = "Há grupo que não existe no catálogo do IBGE. Recarregue a tela."
MSG_PESO_IBGE_AUSENTE = (
    "O IBGE não traz o peso de todos os subitens de um grupo marcado. "
    "Não dá para repartir o gasto sem inventar peso. Atualize o catálogo e tente de novo.")
MSG_SEM_GASTO = "Os grupos marcados não têm gasto na janela. Marque outro grupo."

# Categorias que a regra geral (``grupo_da_categoria``, usada também pela v1) não
# liga a nenhum grupo. Valem só aqui, na v2, e só quando a regra geral não achou.
GRUPO_SUPERMERCADOS = "Alimentação e bebidas"
GRUPO_COMPRAS = "Artigos de residência"
_CATEGORIAS_EXTRAS: dict[str, str] = {
    "supermercados / mercearia / padarias / lojas de conveniencia": GRUPO_SUPERMERCADOS,
    "compras": GRUPO_COMPRAS,
    "compras / varejo": GRUPO_COMPRAS,
}

_TIPOS_DESPESA = {"expense", "saida", "despesa", "despesas"}
_TIPOS_FORA = {"investment", "investimento", "investimentos", "transfer", "transferencia", "transferencias"}


@dataclass(frozen=True)
class ForaDaConta:
    categoria: str
    motivo: str
    total: float


@dataclass(frozen=True)
class PesosReais:
    """Gasto real por grupo do IPCA na janela, e o que ficou fora da conta."""
    inicio: date
    fim: date  # exclusivo
    gasto_por_grupo: dict[str, float] = field(default_factory=dict)
    fora: list[ForaDaConta] = field(default_factory=list)

    @property
    def total(self) -> float:
        return sum(self.gasto_por_grupo.values())

    def peso(self, grupos: Iterable[str] | None = None) -> dict[str, float]:
        """Peso (soma 1) de cada grupo entre os ``grupos`` dados (todos, se ``None``)."""
        escolhidos = list(self.gasto_por_grupo if grupos is None else grupos)
        base = sum(self.gasto_por_grupo.get(g, 0.0) for g in escolhidos)
        if base <= 0:
            return {g: 0.0 for g in escolhidos}
        return {g: self.gasto_por_grupo.get(g, 0.0) / base for g in escolhidos}


def janela(hoje: date, meses: int = MESES_JANELA) -> tuple[date, date]:
    """``[inicio, fim)``: os ``meses`` meses fechados antes do mês de ``hoje``."""
    fim = date(hoje.year, hoje.month, 1)
    return criacao.somar_meses(fim, -meses), fim


def _vencimento(linha: Mapping) -> date | None:
    v = linha.get("vencimento")
    if isinstance(v, datetime):
        return v.date()
    return v if isinstance(v, date) else None


def _sem_fatura_em_dobro(linhas: list[Mapping]) -> list[Mapping]:
    """Cartão: onde há CSV no mês da fatura, as linhas do Open Finance daquela fatura saem."""
    def chave(linha: Mapping):
        v = _vencimento(linha)
        return (linha.get("conta_id"), (v.year, v.month) if v else None)

    com_csv = {chave(linha) for linha in linhas
               if linha.get("account_type") == "credit_card"
               and str(linha.get("source") or "").casefold() == FONTE_PREFERIDA}
    return [linha for linha in linhas
            if not (linha.get("account_type") == "credit_card"
                    and str(linha.get("source") or "").casefold() != FONTE_PREFERIDA
                    and chave(linha) in com_csv)]


def grupo_do_gasto(nome: str) -> tuple[str, bool]:
    """Grupo do IPCA da categoria: a regra geral primeiro, depois as extras da v2."""
    grupo, definido = grupo_da_categoria(nome)
    if definido and grupo != INDICE_GERAL:
        return grupo, True
    extra = _CATEGORIAS_EXTRAS.get(normalizar(nome))
    return (extra, True) if extra else (grupo, definido)


def calcular_pesos_reais(linhas: Iterable[Mapping], hoje: date, meses: int = MESES_JANELA) -> PesosReais:
    """Gasto por grupo do IPCA a partir dos lançamentos. Função pura.

    Cada linha: ``categoria``, ``valor`` (negativo = saída), ``tipo``,
    ``account_type``, ``source``, ``conta_id``, ``vencimento``.
    """
    inicio, fim = janela(hoje, meses)
    na_janela = [linha for linha in linhas
                 if (v := _vencimento(linha)) is not None and inicio <= v < fim]
    gastos: dict[str, float] = defaultdict(float)
    fora: dict[tuple[str, str], float] = defaultdict(float)
    for linha in _sem_fatura_em_dobro(na_janela):
        valor = float(linha.get("valor") or 0.0)
        tipo = normalizar(str(linha.get("tipo") or ""))
        nome = str(linha.get("categoria") or "Sem categoria")
        cat = normalizar(nome)
        if valor >= 0 and tipo not in _TIPOS_DESPESA:
            continue  # entrada, estorno e pagamento recebido na fatura não são gasto
        if valor >= 0:
            continue
        if cat == CATEGORIA_PAGAMENTO_CARTAO:
            fora[(nome, MOTIVO_PAGAMENTO_CARTAO)] += -valor
            continue
        if tipo in _TIPOS_FORA:
            fora[(nome, MOTIVO_INVESTIMENTO)] += -valor
            continue
        if cat == CATEGORIA_A_REVISAR:
            fora[(nome, MOTIVO_A_REVISAR)] += -valor
            continue
        grupo, definido = grupo_do_gasto(nome)
        if not definido or grupo == INDICE_GERAL:
            fora[(nome, MOTIVO_SEM_GRUPO)] += -valor
            continue
        gastos[grupo] += -valor
    lista = sorted((ForaDaConta(c, m, round(t, 2)) for (c, m), t in fora.items()),
                   key=lambda f: -f.total)
    return PesosReais(inicio, fim, {g: round(v, 2) for g, v in gastos.items()}, lista)


_SQL_GASTOS = """
    SELECT
        c.name AS categoria, t.amount AS valor, t.type AS tipo,
        COALESCE(a.type, '') AS account_type, COALESCE(t.source, '') AS source,
        t.account_id::text AS conta_id, t.due_date AS vencimento
    FROM   transactions t
    LEFT JOIN categories c ON c.id = t.category_id
    LEFT JOIN accounts   a ON a.id = t.account_id
    WHERE  t.user_id = :uid
      AND  t.due_date >= :inicio AND t.due_date < :fim
      AND  t.amount < 0
      AND  {realizado}
"""


def ler_lancamentos(user_id: str, inicio: date, fim: date) -> list[dict]:
    """Lançamentos de saída da janela (só leitura). Falha sobe: nunca vira "sem gasto"."""
    from sqlalchemy import text

    from core.database import get_engine

    engine = get_engine()
    if engine is None:
        raise RuntimeError("Engine indisponivel.")
    with engine.connect() as conn:
        rows = conn.execute(text(_SQL_GASTOS.format(realizado=sql_realizado("t", "a"))), {"uid": user_id, "inicio": inicio, "fim": fim}).fetchall()
    return [{"categoria": r.categoria, "valor": float(r.valor), "tipo": r.tipo,
             "account_type": r.account_type, "source": r.source,
             "conta_id": r.conta_id, "vencimento": r.vencimento} for r in rows]


def grupos_do_catalogo(catalogo: CatalogoIpca) -> list[str]:
    """Os grupos do IPCA (nível "grupo") da competência-base, na ordem do catálogo."""
    base = criacao.competencia_base(catalogo)
    return [nome for nome, _ in criacao.folhas_por_grupo(catalogo, base) if nome != criacao.GRUPO_SEM_PAI]


def pesos_dos_subitens(catalogo: CatalogoIpca, peso_por_grupo: Mapping[str, float]) -> dict[str, float]:
    """Reparte o peso de cada grupo entre os subitens-folha, pela proporção do IBGE.

    Peso ausente no IBGE (None) não vira zero nem repartição por igual: sobe erro.
    Peso publicado igual a zero segue valendo zero.
    """
    base = criacao.competencia_base(catalogo)
    folhas = dict(criacao.folhas_por_grupo(catalogo, base))
    saida: dict[str, float] = {}
    for grupo, peso in peso_por_grupo.items():
        if peso <= 0:
            continue
        itens = folhas.get(grupo)
        if not itens:
            raise criacao.CestaInvalida(MSG_GRUPO_INVALIDO)
        if any(i.peso_pct is None for i in itens):
            raise criacao.CestaInvalida(MSG_PESO_IBGE_AUSENTE)
        ibge = [Decimal(i.peso_pct) for i in itens]
        soma = sum(ibge)
        if soma <= 0:
            raise criacao.CestaInvalida(MSG_PESO_IBGE_AUSENTE)
        for item, p in zip(itens, ibge):
            frac = float(p / soma)
            if frac > 0:
                saida[item.codigo] = saida.get(item.codigo, 0.0) + peso * frac
    return saida


def montar_cesta_por_grupos(
    catalogo: CatalogoIpca, grupos: Iterable[str], pesos: PesosReais, agora: datetime,
) -> SnapshotPessoal:
    """Snapshot da cesta com os grupos marcados e o peso real de cada um."""
    marcados = list(dict.fromkeys(grupos))
    if not marcados:
        raise criacao.CestaInvalida(MSG_SEM_GRUPO)
    if not set(marcados) <= set(grupos_do_catalogo(catalogo)):
        raise criacao.CestaInvalida(MSG_GRUPO_INVALIDO)
    peso_grupo = pesos.peso(marcados)
    if sum(peso_grupo.values()) <= 0:
        raise criacao.CestaInvalida(MSG_SEM_GASTO)
    return criacao.montar_cesta(catalogo, pesos_dos_subitens(catalogo, peso_grupo), agora)
