"""Andamento efêmero da geração B3 no processo da API local."""
from collections import deque
from contextlib import contextmanager
from statistics import median
from threading import Lock
from time import monotonic

_lock = Lock()
_ativos: dict[str, dict] = {}
_duracoes: deque[float] = deque(maxlen=5)


class Progresso:
    def __init__(self, chave: str | None):
        self.chave = chave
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

    def iniciar(self):
        self.inicio = monotonic()
        with _lock:
            self.previsao = median(_duracoes) if _duracoes else None
        self.atualizar("Carregando empresas da B3")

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
        with _lock:
            _duracoes.append(monotonic() - self.inicio)

    def remover(self):
        with _lock:
            _ativos.pop(self.chave, None)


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
