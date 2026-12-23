"""Porta única do app para ``yfinance.download``: uma busca por vez.

O ``yf.download`` guarda o resultado de cada símbolo num dicionário global do
módulo (``yfinance.shared._DFS``), zera esse dicionário a cada chamada e espera,
sem prazo, até ele ter todos os símbolos pedidos. Duas chamadas ao mesmo tempo
no mesmo processo se atropelam: a segunda zera o que a primeira já tinha, e a
primeira espera para sempre. O ``timeout`` do yfinance limita cada pedido de
rede, não essa espera. As colunas de uma chamada também podem sair na outra.

Em 23/12/2026 o Dashboard Geral da web parou assim (erro 524), com uma conexão
do banco presa em transação; recarregar não resolvia, porque o ``st.cache_data``
põe as novas tentativas na fila da que travou.

Aqui a busca roda numa thread própria, uma por vez, e quem chama espera no
máximo ``PRAZO_S``, somando a fila e a busca. Vencido o prazo, sobe
``TimeoutError``, e quem chama usa a reserva que já tem para "Yahoo fora do ar".
A busca que estourou continua dona da vez até terminar (soltá-la recriaria a
corrida); enquanto isso, as novas falham na hora, sem esperar.

Jobs de ``data_pipeline/`` e ``scripts/`` chamam o yfinance direto: rodam num
processo próprio, uma chamada depois da outra.
"""
from __future__ import annotations

import logging
import threading
import time

logger = logging.getLogger(__name__)

#: Prazo total da chamada. Abaixo dos 100 s em que a Cloudflare desiste.
PRAZO_S = 40.0

_vez = threading.Lock()
_estourada = threading.Event()


def baixar(*args, **kwargs):
    """``yf.download`` com os mesmos argumentos, sem concorrência e com prazo."""
    import yfinance as yf

    download = yf.download
    limite = time.monotonic() + PRAZO_S
    if _estourada.is_set() or not _vez.acquire(timeout=PRAZO_S):
        raise TimeoutError("outra busca no Yahoo ainda não terminou")

    saida: dict = {}
    # Decide, sem corrida, quem chegou primeiro: o fim da busca ou o prazo.
    fim = threading.Lock()

    def _rodar():
        try:
            saida["valor"] = download(*args, **kwargs)
        except BaseException as exc:  # noqa: BLE001 - relançada em quem chamou
            saida["erro"] = exc
        finally:
            with fim:
                saida["pronta"] = True
                _estourada.clear()
                _vez.release()

    trabalho = threading.Thread(target=_rodar, name="yahoo-lote", daemon=True)
    try:
        trabalho.start()
    except BaseException:
        _vez.release()
        raise
    trabalho.join(max(0.0, limite - time.monotonic()))
    with fim:
        if not saida.get("pronta"):
            _estourada.set()
            logger.warning("Busca no Yahoo passou de %.0f s; seguindo sem ela", PRAZO_S)
            raise TimeoutError("a busca no Yahoo passou do prazo")
    if "erro" in saida:
        raise saida["erro"]
    return saida["valor"]
