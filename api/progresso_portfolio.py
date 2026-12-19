"""Andamento por pedido e duração por modalidade no processo da API local."""
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from statistics import median
from threading import Lock
from time import monotonic
from uuid import UUID

_lock = Lock()
_ativos: dict[str, dict] = {}
_duracoes: dict[str, deque[float]] = {}
_atual: ContextVar["Progresso | None"] = ContextVar("progresso_portfolio", default=None)


class Progresso:
    def __init__(self, chave: str | None, modo: str = "b3"):
        self.chave = chave
        self.modo = modo
        self.cache = False
        self.inicio = self.inicio_segmentos = monotonic()
        self.previsao = None

    def atualizar(self, etapa: str, fracao: float | None = None, tempo_etapa=None):
        if not self.chave:
            return
        with _lock:
            _ativos[self.chave] = {
                "etapa": etapa, "fracao": fracao,
                "duracao_estimada": self.previsao, "inicio": self.inicio,
                "fim_etapa": monotonic() + tempo_etapa if tempo_etapa is not None else None,
            }

    def iniciar(self, etapa="Carregando empresas da B3"):
        self.inicio = monotonic()
        with _lock:
            amostras = _duracoes.get(self.modo)
            self.previsao = median(amostras) if amostras else None
        self.atualizar(etapa)

    @contextmanager
    def etapa(self, texto: str):
        self.atualizar(texto)
        yield

    def segmentos(self, fracao: float, texto: str):
        if fracao == 0:
            self.inicio_segmentos = monotonic()
        restante = None
        if 0 < fracao < 1:
            restante = (monotonic() - self.inicio_segmentos) * (1 - fracao) / fracao
        self.atualizar(texto.split(":")[0], fracao, restante)

    def concluir(self):
        if self.cache:
            return
        with _lock:
            _duracoes.setdefault(self.modo, deque(maxlen=5)).append(monotonic() - self.inicio)

    def remover(self):
        with _lock:
            _ativos.pop(self.chave, None)


@contextmanager
def acompanhar(chave: UUID | str | None, modo: str, inicio: str):
    progresso = Progresso(str(chave) if chave else None, modo)
    token = _atual.set(progresso)
    try:
        progresso.iniciar(inicio)
        yield progresso
    finally:
        _atual.reset(token)
        progresso.remover()


def etapa(texto: str, *, cache=False):
    progresso = _atual.get()
    if progresso is not None:
        progresso.cache |= cache
        progresso.atualizar(texto)


def consultar(chave: str) -> dict:
    with _lock:
        if chave not in _ativos:
            return {}
        dados = _ativos[chave].copy()
        agora = monotonic()
        dados["decorrido"] = agora - dados.pop("inicio")
        fim = dados.pop("fim_etapa")
        dados["restante_etapa"] = max(0, fim - agora) if fim else None
        return dados
