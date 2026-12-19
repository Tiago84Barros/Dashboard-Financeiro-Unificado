"""Guarda: estudo novo só lê a base congelada.

Todo script de estudo novo em ``scripts/`` (prefixos abaixo) tem de usar
``core.base_validada`` -- o ``LeitorBase`` lê só da versão aprovada, falha se
o dado mudou e devolve o carimbo da versão que o estudo grava.

Os estudos antigos ficam na lista congelada ``LEGADO``: rodaram antes da base
validada existir (15/12/2026) e não são apagados nem reescritos aqui. A lista
só encolhe: quem migrar um estudo antigo para o leitor tira o nome dela.
"""
from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PREFIXOS = re.compile(r"^(estudo|medir|backtest|sensibilidade|avaliar|comparar|regua)_.*\.py$")
USA_BASE = re.compile(r"^\s*(from|import)\s+core\.base_validada", re.M)

LEGADO = frozenset({
    "avaliar_jev_cartao", "avaliar_provedor_llm", "backtest_macro_tilt",
    "comparar_estrategias_b3", "estudo_fii_contra_ifix", "estudo_fii_corte_por_tipo",
    "estudo_fii_corte_score", "estudo_fii_macro_relatorios", "estudo_regua_disponibilidade",
    "estudo_regua_sortino_cdi", "medir_ajuste_historical_prices",
    "medir_carteiras_aleatorias_b3", "medir_choque_eleitoral", "medir_decaimento_lideranca_b3",
    "medir_divergencia_brapi_cvm", "medir_estrategias_fundamentalistas_b3",
    "medir_h6_idade_observacao", "medir_integridade_fii", "medir_lider_filtro_nota_fatores_b3",
    "medir_mortalidade_operacional_us", "medir_mortalidade_us", "medir_nota_fatores_b3",
    "medir_oos_carteira_b3", "medir_proventos_b3", "medir_risco_ajustado_cdi",
    "medir_safras_fii", "medir_turnover_painel_us", "medir_vantagem_oos",
    "sensibilidade_retorno_deslistagem_us",
})


def _estudos():
    return sorted(p for p in (RAIZ / "scripts").glob("*.py") if PREFIXOS.match(p.name))


def test_estudo_novo_le_a_base_congelada():
    fora = [p.name for p in _estudos()
            if p.stem not in LEGADO and not USA_BASE.search(p.read_text(encoding="utf-8"))]
    assert not fora, (
        "estudo novo sem a base congelada: " + ", ".join(fora) + ". Leia os dados por "
        "core.base_validada.LeitorBase e grave base.carimbo() junto do resultado "
        "(ver docs/base_validada.md).")


def test_legado_so_encolhe():
    existentes = {p.stem for p in _estudos()}
    sobra = sorted(LEGADO - existentes)
    assert not sobra, f"tire da lista LEGADO os estudos que não existem mais: {sobra}"


def test_guarda_pega_estudo_sem_leitor(tmp_path):
    p = tmp_path / "estudo_novo.py"
    p.write_text("import pandas as pd\n", encoding="utf-8")
    assert PREFIXOS.match(p.name) and not USA_BASE.search(p.read_text())
    p.write_text("from core.base_validada import LeitorBase\n", encoding="utf-8")
    assert USA_BASE.search(p.read_text())
