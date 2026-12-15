"""A medição do 🎯 Grau de Confiança: o caminho caro, num lugar só.

Mede todas as seções (``core.confianca_secao.relatorio``), a tabela do rigor
dos três motores (``core.validacao_motor.comparacao_de_rigor``) e grava as
duas num snapshot (``core.confianca_snapshot.gravar``).

Dois botões chamam esta função, e só eles: "🔄 Medir agora" / "🔄 Recalcular"
do Streamlit (``views/confianca.py``) e os mesmos dois da web
(``api/confianca_acoes.py``). Uma função única, e não duas cópias, para que a
regra do rigor -- medido de novo a cada clique, nunca servido de cache, e
``None`` quando um motor estoura -- não fique certa num caminho só.

Abrir a aba não mede: ela lê a última medição gravada
(``confianca_snapshot.carregar_ultimo``).
"""
from __future__ import annotations

import logging
from datetime import datetime

from core import confianca_snapshot
from core.confianca_secao import relatorio

_log = logging.getLogger(__name__)


def rigor_dos_motores(engine=None) -> dict:
    """As três notas na mesma lista de perguntas (A-162), no formato gravável.

    Cada célula é ``(ok, detalhe)`` ou ``None`` (pergunta não declarada pelo
    motor). Sem cache: um recálculo pedido à mão quer o número de agora, e
    servir cache aqui gravaria no snapshot novo uma metade velha com o carimbo
    da hora atual.
    """
    from core.validacao_motor import DIMENSOES, comparacao_de_rigor
    comp = comparacao_de_rigor(engine=engine)
    return {"dimensoes": list(DIMENSOES),
            "motores": {classe: {d: (None if p is None else (p.ok, p.detalhe))
                                 for d, p in dims.items()}
                        for classe, dims in comp.items()}}


def medir_e_gravar(engine=None) -> datetime:
    """Mede tudo, grava o snapshot e devolve o instante gravado.

    Uma seção que estoura já vira "Não medido" dentro de ``relatorio``. O rigor
    que estoura vira ``None``: a tabela some da tela, as seções ficam. Levanta
    ``confianca_snapshot.TabelaAusente`` quando a migration 071 falta, para
    que o clique nunca termine calado na mesma tela vazia.
    """
    secoes = relatorio(engine)
    try:
        rigor = rigor_dos_motores(engine)
    except Exception as exc:  # noqa: BLE001
        _log.warning("Rigor dos motores não medido: %s.", type(exc).__name__)
        rigor = None
    return confianca_snapshot.gravar(secoes, rigor, engine=engine)
