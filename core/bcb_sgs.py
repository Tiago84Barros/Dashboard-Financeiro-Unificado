"""Reserva do BCB/SGS: o web service SOAP legado em ``www3.bcb.gov.br``.

Em 03/10/2026 o host da API REST (``api.bcb.gov.br``) deixou de existir no DNS
autoritativo do BCB -- NXDOMAIN pelo 8.8.8.8, pelo 1.1.1.1, daqui e dos EUA. O
``update_bcb`` do GitHub Actions, que até 02/10 gravava os 17 anos de
``public.macro``, passou a voltar com 0 pontos em todas as séries. O SOAP
(``FachadaWSSGS.getValoresSeriesXML``) continuou respondendo, de dentro e de
fora do Brasil, e devolve 2010-2026 de uma série diária numa chamada só.

A API REST continua sendo a primeira tentativa (é a documentada); esta é a
reserva de quem a consome: ``scripts.seed_macro_bcb`` e
``core.rentabilidade.baixar_cdi_bcb``.
"""
from __future__ import annotations

import html
import logging
import re
import threading
import time
from datetime import date, timedelta
from decimal import Decimal

logger = logging.getLogger(__name__)

URL_SOAP = "https://www3.bcb.gov.br/wssgs/services/FachadaWSSGS"

_ENVELOPE = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
    'xmlns:pub="http://publico.ws.casosdeuso.sgs.pec.bcb.gov.br">'
    "<soapenv:Body><pub:getValoresSeriesXML>"
    "<codigosSeries><item>{codigo}</item></codigosSeries>"
    "<dataInicio>{ini}</dataInicio><dataFim>{fim}</dataFim>"
    "</pub:getValoresSeriesXML></soapenv:Body></soapenv:Envelope>"
)

_ITEM = re.compile(r"<DATA>\s*([^<]*?)\s*</DATA>\s*<VALOR>\s*([^<]*?)\s*</VALOR>", re.S)
_FAULT = re.compile(r"<faultstring>(.*?)</faultstring>", re.S)


def _data(texto: str) -> date:
    """``D/M/AAAA`` (diária) ou ``M/AAAA`` (mensal, vira o dia 1 como na REST)."""
    partes = [int(p) for p in texto.split("/")]
    if len(partes) == 3:
        return date(partes[2], partes[1], partes[0])
    if len(partes) == 2:
        return date(partes[1], partes[0], 1)
    raise ValueError(texto)


def parse_sgs_xml(resposta: str) -> dict[date, float]:
    """Pontos de ``getValoresSeriesXML``. Ignora item sem data ou valor legível.

    O XML das séries vem escapado dentro de uma string SOAP; ``html.unescape``
    o devolve à forma ``<ITEM><DATA>..</DATA><VALOR>..</VALOR>``.
    """
    out: dict[date, float] = {}
    for bruto_data, bruto_valor in _ITEM.findall(html.unescape(resposta or "")):
        try:
            out[_data(bruto_data)] = float(bruto_valor.replace(",", "."))
        except ValueError:
            continue
    return out


def baixar_sgs_soap(codigo: int, inicio: date, fim: date,
                    timeout: float = 60.0) -> tuple[dict[date, float], str | None]:
    """Série ``codigo`` entre ``inicio`` e ``fim`` pelo SOAP.

    Devolve ``(serie, motivo)``: ``motivo`` é ``None`` quando a chamada
    respondeu, mesmo sem pontos no intervalo; senão diz por que falhou.
    """
    import requests

    corpo = _ENVELOPE.format(codigo=int(codigo), ini=f"{inicio:%d/%m/%Y}",
                             fim=f"{fim:%d/%m/%Y}")
    try:
        r = requests.post(URL_SOAP, data=corpo.encode("utf-8"), timeout=timeout,
                          headers={"Content-Type": "text/xml; charset=utf-8",
                                   "SOAPAction": ""})
    except Exception as exc:  # noqa: BLE001 -- motivo vai para quem chamou
        logger.warning("[bcb_sgs] SOAP %s não respondeu (%s).", codigo, type(exc).__name__)
        return {}, f"o SOAP do SGS não respondeu ({type(exc).__name__})"
    falha = _FAULT.search(r.text or "")
    if falha:
        return {}, f"o SOAP do SGS recusou a série {codigo}: {falha.group(1).strip()[:200]}"
    if not r.ok:
        return {}, f"o SOAP do SGS respondeu HTTP {r.status_code}"
    return parse_sgs_xml(r.text), None


def ultimo_valor_sgs(codigo: int, janela_dias: int = 45,
                     timeout: float = 8.0) -> float | None:
    """Último ponto da série ``codigo``: REST primeiro, SOAP como reserva.

    ``janela_dias`` precisa cobrir a defasagem da série (mensal publica com
    ~40 dias de atraso). ``None`` quando as duas vias falham -- quem chama
    mostra "indisponível", nunca um valor fixo.
    """
    from datetime import timedelta

    import requests

    try:
        r = requests.get(
            f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{int(codigo)}"
            "/dados/ultimos/1?formato=json",
            timeout=timeout,
        )
        if r.ok and r.json():
            return float(str(r.json()[0]["valor"]).replace(",", "."))
    except Exception:  # noqa: BLE001 -- REST fora do ar cai no SOAP
        pass

    hoje = date.today()
    serie, _motivo = baixar_sgs_soap(codigo, hoje - timedelta(days=janela_dias),
                                     hoje, timeout=timeout)
    if not serie:
        return None
    return serie[max(serie)]


# ── TR ───────────────────────────────────────────────────────────────────────

SERIE_TR = 226
#: A REST recusa mais de dez anos de série diária num pedido só.
_ANOS_POR_PEDIDO = 9
_ESPERA_APOS_FALHA = 600.0
_tr_lida: dict[date, tuple[date, dict[date, Decimal]]] = {}
_tr_falhou_em: dict[date, float] = {}
_trava_tr = threading.Lock()


def _tr_rest(inicio: date, fim: date, timeout: float) -> dict[date, Decimal]:
    import requests

    r = requests.get(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{SERIE_TR}/dados",
                     params={"formato": "json", "dataInicial": f"{inicio:%d/%m/%Y}",
                             "dataFinal": f"{fim:%d/%m/%Y}"}, timeout=timeout)
    r.raise_for_status()
    # Há mais de uma linha por data de início; vale a última, a do mês cheio.
    return {_data(p["data"]): Decimal(str(p["valor"]).replace(",", ".")) for p in r.json()}


def _baixar_tr(inicio: date, fim: date, timeout: float) -> dict[date, Decimal]:
    serie: dict[date, Decimal] = {}
    while inicio <= fim:
        ate = min(fim, date(inicio.year + _ANOS_POR_PEDIDO, inicio.month, 1))
        parte = None
        # A primeira consulta às vezes estoura o tempo e a seguinte sai em menos de 1 s.
        for _ in range(2):
            try:
                parte = _tr_rest(inicio, ate, timeout)
                break
            except Exception as exc:  # noqa: BLE001 - a reserva tenta em seguida
                logger.warning("[bcb_sgs] TR pela REST falhou (%s).", type(exc).__name__)
        if parte is None:
            soap, motivo = baixar_sgs_soap(SERIE_TR, inicio, ate, timeout=timeout * 2)
            if motivo:
                return {}
            parte = {d: Decimal(str(v)) for d, v in soap.items()}
        serie.update(parte)
        inicio = ate + timedelta(days=1)
    return serie


def tr_mensal(inicio: date, hoje: date, timeout: float = 8.0) -> dict[date, Decimal]:
    """TR em % do mês que começa em cada data, desde ``inicio``. Lida uma vez por dia.

    Se o Banco Central não responde, vale a última leitura deste processo; sem ela,
    vazio, e quem chama avisa que a correção ficou de fora.
    """
    with _trava_tr:
        lida_em, serie = _tr_lida.get(inicio, (None, {}))
        falhou = _tr_falhou_em.get(inicio)
        esperando = falhou is not None and time.monotonic() - falhou < _ESPERA_APOS_FALHA
        if lida_em == hoje or esperando:
            return serie
        nova = _baixar_tr(inicio, hoje, timeout)
        if not nova:
            _tr_falhou_em[inicio] = time.monotonic()
            return serie
        _tr_falhou_em.pop(inicio, None)
        _tr_lida[inicio] = (hoje, nova)
        return nova
