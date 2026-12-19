from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal

from core.ipca_pessoal_v2.mapeamento import (
    MapeamentoCategorias,
    calcular_preenchimento_grupos,
)
from core.ipca_pessoal_v2.motor import distribuir_pesos_grupo_para_subitens
from core.ipca_pessoal_v2.snapshot import criar_snapshot, serializar_snapshot


@dataclass(frozen=True)
class _Item:
    codigo: str
    pai: str | None
    nome: str
    peso_pct: Decimal | None


class _Catalogo:
    def __init__(self) -> None:
        self._itens = {
            "alimentacao": _Item("alimentacao", None, "Alimentação e bebidas", None),
            "transporte": _Item("transporte", None, "Transportes", None),
            "a1": _Item("a1", "alimentacao", "Arroz", Decimal("40")),
            "a2": _Item("a2", "alimentacao", "Feijão", Decimal("60")),
            "t1": _Item("t1", "transporte", "Ônibus", Decimal("100")),
        }

    def competencias(self):
        return (date(2026, 12, 1),)

    def folhas(self, _competencia):
        return tuple(self._itens[codigo] for codigo in ("a1", "a2", "t1"))

    def item(self, _competencia, codigo):
        return self._itens.get(codigo)


def test_auto_preenchimento_e_edicao_manual_por_grupo_geram_snapshot_identico():
    """Uma divergência quebraria a auditabilidade entre os dois fluxos de entrada."""
    mapeamento = MapeamentoCategorias(
        versao="2026-12-07.1", sha256="b" * 64,
        categorias={"Mercado": "Alimentação e bebidas", "Combustível": "Transportes"},
    )
    auto = calcular_preenchimento_grupos(
        [{"Mercado": Decimal("60"), "Combustível": Decimal("40")}], mapeamento
    )
    catalogo = _Catalogo()
    pesos_auto = distribuir_pesos_grupo_para_subitens(auto.pesos_grupo, catalogo)
    pesos_manual = distribuir_pesos_grupo_para_subitens(
        {"Alimentação e bebidas": 60, "Transportes": 40}, catalogo
    )
    comum = dict(
        base=date(2026, 12, 1),
        created_at=datetime(2026, 12, 31, tzinfo=timezone.utc),
        valid_from=date(2027, 1, 1),
        catalogo_sha256="c" * 64,
        mapping_version_id=mapeamento.versao,
        mapping_yaml_hash=mapeamento.sha256,
        cobertura_declarada=auto.cobertura_declarada,
        orcamento_periodo="media_3_meses",
        origem_peso={codigo: "user_group" for codigo in pesos_auto},
    )

    snapshot_auto = criar_snapshot(pesos_entrada=pesos_auto, **comum)
    snapshot_manual = criar_snapshot(pesos_entrada=pesos_manual, **comum)

    assert pesos_auto == pesos_manual
    assert serializar_snapshot(snapshot_auto) == serializar_snapshot(snapshot_manual)
