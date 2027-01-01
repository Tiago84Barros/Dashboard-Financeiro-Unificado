"""Gera ``data/public/globo_empresas.json.gz``: onde fica cada empresa do globo.

Só leitura no armazém local, na SEC, na CVM e no IBGE. Sem lugar conhecido, a
empresa entra em ``sem_lugar`` e nunca recebe um ponto inventado.

``market_us.companies.country`` NÃO é confiável por inteiro: o lote de
``scripts/ingerir_fundamentos_deslistadas_por_cik_us.py`` gravou nela o estado
de registro legal (Delaware, quase sempre). Para as empresas CRIADAS desde o
primeiro lote o endereço comercial é relido na SEC; as anteriores vêm de
``addresses.business``. A marca é ``created_at``: ``updated_at`` muda em qualquer
UPDATE (gatilho da tabela) e faria o registro legal passar por sede.

Os fundos imobiliários guardam TODOS os estados onde têm imóvel, com a parte de
cada um (informe trimestral da CVM; sem informe recente, a lista de imóveis).
Fundo de dívida ou de energia não tem imóvel a informar: entra pelo relatório do
gestor (``data/public/fii_locais_relatorios.json``, transcrito à mão), e a linha
diz que o lugar é do devedor, da garantia ou da usina.

Uso: ``python scripts/gerar_globo_empresas.py [--so fiis]``
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import re
import sys
import threading
import time
import unicodedata
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RELATORIOS = RAIZ / "data/public/fii_locais_relatorios.json"
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from scripts.globo_lugares import LUGARES_SEC, LUGARES_UF, Lugar  # noqa: E402

DESTINO = RAIZ / "data" / "public" / "globo_empresas.json.gz"
PRIMEIRO_LOTE_DE_REGISTRO_LEGAL = "2026-12-11"
AGENTE = "generic-research-client/1.0"
URL_SEC = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
URL_IBGE = "https://servicodados.ibge.gov.br/api"
SEC_POR_SEGUNDO = 6


# ------------------------------------------------------------------ contas puras
def normalizar(texto: str) -> str:
    sem = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", sem.upper()).split())


def endereco_comercial(resposta: dict) -> str | None:
    """Código do endereço COMERCIAL; o estado de incorporação nunca serve."""
    end = (resposta.get("addresses") or {}).get("business") or {}
    codigo = end.get("stateOrCountry") or end.get("countryCode")
    return str(codigo).strip().upper() if codigo else None


def pais_guardado(linha: dict) -> str | None:
    """``companies.country`` só quando não pode ser estado de registro legal."""
    if str(linha["criada"]) >= PRIMEIRO_LOTE_DE_REGISTRO_LEGAL:
        return None
    return _limpo(linha["country"]).upper() or None


#: Informe mais velho que isto cede o lugar à lista de imóveis, quando ela existe.
MESES_DO_INFORME = 24
#: Informe que diz o estado de menos que isto do fundo também cede o lugar à lista.
MINIMO_LOCALIZADO = 0.5
#: Soma declarada até aqui é arredondamento; acima, a unidade é outra.
SOMA_MAXIMA = 1.05
#: Só se escreve a parte sem estado a partir daqui (o mesmo corte de ``geometria.ts``).
FALTA_MINIMA = 0.05


def _pela_lista(linhas: list[dict]) -> tuple[list[tuple[str, float]], str] | None:
    """Parte por número de imóveis. Uma fonte só por fundo: duas repetem imóvel.

    Imóvel sem UF válida conta no total: sem isso, 3 de 10 virariam 3 de 4.
    """
    por_fonte: dict[str, Counter] = defaultdict(Counter)
    total: Counter = Counter()
    for linha in linhas:
        fonte = str(linha.get("fonte"))
        total[fonte] += 1
        if linha["uf"] in LUGARES_UF:
            por_fonte[fonte][linha["uf"]] += 1
    if not por_fonte:
        return None
    fonte, contagem = max(por_fonte.items(), key=lambda kv: (sum(kv[1].values()), kv[0]))
    dia = max(linha["dia"] for linha in linhas if str(linha.get("fonte")) == fonte)
    return [(uf, n / total[fonte]) for uf, n in contagem.items()], dia


def _pelo_informe(linhas: list[dict]) -> tuple[list[tuple[str, float]], float]:
    """Parte de cada estado no fundo e quanto do fundo o informe localiza.

    O armazém guarda os pesos somando 1 só entre os imóveis com estado; ``total``
    é a soma que o fundo declarou. Acima do todo a unidade é outra (há fundo com
    8,9), e sem ``total`` não se sabe: nos dois casos fica a proporção.
    """
    total = linhas[0].get("total")
    localizado = min(float(total), 1.0) if total and 0 < float(total) <= SOMA_MAXIMA else 1.0
    pesos: Counter = Counter()
    for x in linhas:
        pesos[x["uf"]] += float(x["peso"]) * localizado
    return list(pesos.items()), localizado


def estados_do_fundo(informe: list[dict], lista: list[dict],
                     hoje: str) -> tuple[list[tuple[str, float | None]], str] | None:
    """Todos os estados onde o fundo tem imóvel, com a parte de cada um no fundo.

    ``informe``: linhas do informe trimestral da CVM (uf, peso, dia, publicado,
    total); vale a data mais recente e, nela, a última versão publicada.
    ``lista``: imóveis (uf, fonte, dia). A lista vale no lugar do informe velho
    ou que localiza menos da metade do fundo. Estado que só a outra fonte tem
    entra SEM parte (``None``): o imóvel existe, o tamanho não é comparável.
    """
    def com_uf(linhas: list[dict]) -> list[dict]:
        return [{**x, "uf": str(x.get("uf") or "").strip().upper()} for x in linhas]

    lista = com_uf(lista)
    informe = [x for x in com_uf(informe) if x["uf"] in LUGARES_UF and float(x["peso"] or 0) > 0]
    contada = _pela_lista(lista)
    lista = [x for x in lista if x["uf"] in LUGARES_UF]
    velho, localizado = True, 0.0
    declaradas: list[tuple[str, float]] = []
    if informe:
        dia, publicado = max((x["dia"], x["publicado"]) for x in informe)
        velho = _meses_ate(dia, hoje) > MESES_DO_INFORME
        declaradas, localizado = _pelo_informe(
            [x for x in informe if (x["dia"], x["publicado"]) == (dia, publicado)])
    partes: list[tuple[str, float | None]]
    if informe and not (contada and (velho or localizado < MINIMO_LOCALIZADO)):
        partes = [*declaradas]
        frase = "na renda do fundo (ou no valor investido, se falta a renda), informe de"
        outros = {x["uf"] for x in lista if x["dia"] > dia}
    elif contada:
        (contadas, dia), frase = contada, "no número de imóveis, lista de"
        partes, outros = [*contadas], set() if velho else {uf for uf, _ in declaradas}
    else:
        return None
    falta = 1 - sum(parte or 0 for _, parte in partes)
    partes += [(uf, None) for uf in sorted(outros - {uf for uf, _ in partes})]
    partes.sort(key=lambda kv: (-(kv[1] or 0), kv[0]))
    resto = f". Sem estado informado: {100 * falta:.0f}%" if falta >= FALTA_MINIMA else ""
    return partes, f"Parte {frase} {dia[5:7]}/{dia[:4]}{resto}"


#: O que há em cada lugar do relatório do gestor: nome na tela e frase do detalhe.
TIPOS_DO_RELATORIO = {
    "devedores": ("quem tomou os empréstimos", "Onde atuam os devedores dos empréstimos do fundo"),
    "garantias": ("imóveis ligados aos empréstimos", "Onde ficam os imóveis ligados aos empréstimos do fundo"),
    "usinas": ("usinas de energia solar", "Onde ficam as usinas de energia solar do fundo"),
}


def _meses_ate(mes: str, hoje: str) -> int:
    return (int(hoje[:4]) - int(mes[:4])) * 12 + int(hoje[5:7]) - int(mes[5:7])


def locais_do_relatorio(ficha: dict, hoje: str) -> tuple[list[tuple[str, float | None]], str, str] | None:
    """Lugares que só o relatório do gestor diz: (partes, detalhe, tipo na tela).

    O arquivo é transcrito à mão: valor impossível para a geração. Relatório mais
    velho que ``MESES_DO_INFORME`` deixa de valer.
    """
    partes = list(ficha["partes"].items())
    numeros = [parte for _, parte in partes if parte is not None]
    if (ficha["tipo"] not in TIPOS_DO_RELATORIO or not partes or any(uf not in LUGARES_UF for uf, _ in partes)
            or len(numeros) not in (0, len(partes)) or any(x < 0 for x in numeros) or sum(numeros) > 1.01):
        raise ValueError(f"relatório de gestor incoerente: {ficha}")
    if _meses_ate(ficha["mes"], hoje) > MESES_DO_INFORME:
        return None
    partes.sort(key=lambda kv: (-(kv[1] or 0), kv[0]))
    nome, frase = TIPOS_DO_RELATORIO[ficha["tipo"]]
    propriedade = "" if ficha["tipo"] == "usinas" else "; não são imóveis do fundo"
    falta = 1 - sum(numeros)
    resto = (". O relatório não diz a parte de cada estado" if not numeros
             else f". Sem estado informado: {100 * falta:.0f}%" if falta >= FALTA_MINIMA else "")
    return partes, f"{frase}{propriedade}. Relatório do gestor de {ficha['mes'][5:]}/{ficha['mes'][:4]}{resto}", nome


def montar_mercado(fonte: str, empresas: list[dict]) -> dict:
    """``empresas``: tickers, nome, setor, lugar (ou None) e detalhe opcional.

    ``locais`` (só fundos): todos os lugares com a parte de cada um, o principal
    primeiro. Entra como sexto campo da linha: ``[[lugar, parte ou null], ...]``.
    ``tipo``: o que há nesses lugares, quando não é imóvel do fundo (sétimo campo).
    """
    lugares: dict[Lugar, int] = {}
    setores: dict[str, int] = {}
    linhas, fora = [], []
    for emp in sorted(empresas, key=lambda x: x["tickers"][0]):
        if emp["lugar"] is None:
            fora.extend(emp["tickers"])
            continue
        lugar = lugares.setdefault(tuple(emp["lugar"]), len(lugares))
        setor = setores.setdefault(emp["setor"], len(setores)) if emp["setor"] else -1
        locais = [[lugares.setdefault(tuple(onde), len(lugares)), None if parte is None else round(parte, 3)]
                  for onde, parte in emp.get("locais") or []]
        linhas.append([" ".join(emp["tickers"]), emp["nome"], setor, lugar,
                       *([emp.get("detalhe") or ""] if emp.get("detalhe") or locais else []),
                       *([locais] if locais else []),
                       *([emp["tipo"]] if locais and emp.get("tipo") else [])])
    return {"fonte": fonte, "lugares": [list(x) for x in lugares],
            "setores": list(setores), "empresas": linhas, "sem_lugar": sorted(fora)}


#: Estados que lideram em registro legal, com a fatia máxima plausível como SEDE.
TETO_DE_SEDE = {"Delaware": 0.02, "Nevada": 0.05}


def _locais_coerentes(locais: list, principal: int, n_lugares: int) -> bool:
    onde = [x[0] for x in locais]
    return (bool(onde) and onde[0] == principal and len(set(onde)) == len(onde)
            and all(0 <= x < n_lugares for x in onde) and sum(x[1] or 0 for x in locais) <= 1.01)


def conferir(mercados: dict) -> None:
    """Recusa publicar arquivo incoerente ou com registro legal no lugar da sede."""
    for chave, m in mercados.items():
        if not m["empresas"]:
            raise ValueError(f"{chave}: nenhuma empresa com lugar")
        vistos: set[str] = set()
        for tickers, nome, setor, lugar, *resto in m["empresas"]:
            codigos = set(tickers.split())
            if not (nome and 0 <= lugar < len(m["lugares"]) and -1 <= setor < len(m["setores"])):
                raise ValueError(f"{chave}: linha incoerente em {tickers}")
            if len(resto) > 1 and not _locais_coerentes(resto[1], lugar, len(m["lugares"])):
                raise ValueError(f"{chave}: lugares incoerentes em {tickers}")
            if codigos & vistos:
                raise ValueError(f"{chave}: código repetido em {tickers}")
            vistos |= codigos
        if vistos & set(m["sem_lugar"]):
            raise ValueError(f"{chave}: código com lugar e sem lugar ao mesmo tempo")
    if "eua" in mercados:
        m = mercados["eua"]
        nomes = Counter(m["lugares"][e[3]][0] for e in m["empresas"])
        for estado, teto in TETO_DE_SEDE.items():
            if nomes[estado] > teto * len(m["empresas"]):
                raise ValueError(f"eua: {estado} com {nomes[estado]} sedes; parece registro legal")


# ------------------------------------------------------------------------ fontes
def _baixar(url: str, tentativas: int = 3) -> bytes:
    for vez in range(tentativas):
        try:
            pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
            corpo = urllib.request.urlopen(pedido, timeout=60).read()
            return gzip.decompress(corpo) if corpo[:2] == b"\x1f\x8b" else corpo
        except OSError:
            if vez == tentativas - 1:
                raise
            time.sleep(2 * (vez + 1))
    raise AssertionError("inalcançável")


class _Ritmo:
    def __init__(self, por_segundo: float):
        self._passo, self._proximo, self._trava = 1 / por_segundo, 0.0, threading.Lock()

    def esperar(self) -> None:
        with self._trava:
            agora = time.monotonic()
            vez = max(agora, self._proximo)
            self._proximo = vez + self._passo
        time.sleep(max(0.0, vez - agora))


def _ler(consulta: str) -> list[dict]:
    import sqlalchemy as sa

    from scripts.publish_fii_selection_from_local import _warehouse_url
    with sa.create_engine(_warehouse_url()).connect() as con:
        return [dict(r) for r in con.execute(sa.text(consulta)).mappings()]


def _limpo(valor) -> str:
    texto = str(valor or "").strip()
    return "" if texto.lower() in ("nan", "none") else texto


def _universo_da_tela(linhas: list[dict]) -> list[dict]:
    """Mesmo corte da leitura da tela (`core.us_read._snapshot_df`)."""
    import pandas as pd

    from core.us_read import _apenas_acoes, _apenas_ativas
    quadro = _apenas_acoes(_apenas_ativas(pd.DataFrame(linhas)))
    mantidos = set(quadro["symbol"])
    return [x for x in linhas if x["symbol"] in mantidos]


def coletar_eua() -> list[dict]:
    linhas = _ler("""
        select s.symbol, s.sector, s.industry, s.security_type, s.is_reit, s.reit_election,
               s.is_active, s.is_investment_company, case when s.metrics is null then null
               else coalesce(s.metrics->>'_revenue', '') end as _receita_json, c.id, c.cik, c.name, c.country,
               c.updated_at::date::text as dia, c.created_at::date::text as criada,
               coalesce(a.is_active, false) as ativo
        from market_us.company_snapshots s
        join market_us.assets a on a.symbol = s.symbol
        join market_us.companies c on c.id = a.company_id
        where s.is_active""")
    linhas = _universo_da_tela(linhas)
    # Símbolo reaproveitado: vale a empresa de quem o usa hoje.
    por_simbolo: dict[str, dict] = {}
    for linha in sorted(linhas, key=lambda x: (x["ativo"], x["dia"], x["id"])):
        por_simbolo[linha["symbol"]] = linha
    grupos: dict[int, list[dict]] = defaultdict(list)
    for linha in por_simbolo.values():
        grupos[linha["id"]].append(linha)

    ritmo, falhas = _Ritmo(SEC_POR_SEGUNDO), []

    def codigo(linha: dict) -> str | None:
        guardado = pais_guardado(linha)
        if guardado:
            return guardado
        ritmo.esperar()
        try:
            return endereco_comercial(json.loads(_baixar(URL_SEC.format(cik=int(linha["cik"])))))
        except (OSError, TypeError, ValueError):
            falhas.append(linha["symbol"])
            return None

    donos = [g[0] for g in grupos.values()]
    with ThreadPoolExecutor(6) as fila:
        codigos = list(fila.map(codigo, donos))
    desconhecidos = Counter(c for c in codigos if c and c not in LUGARES_SEC)
    print(f"  SEC sem resposta: {len(falhas)}; códigos sem lugar: {dict(desconhecidos)}")
    return [{"tickers": sorted(x["symbol"] for x in grupo), "nome": _limpo(grupo[0]["name"]),
             "setor": _limpo(grupo[0]["sector"]), "lugar": LUGARES_SEC.get(cod or "")}
            for grupo, cod in zip(grupos.values(), codigos)]


def coletar_b3() -> list[dict]:
    from core.cvm_cadastro import CAD_URL, cnpj_digits
    from core.empresas_b3_setores import eh_acao

    texto = _baixar(CAD_URL).decode("latin-1")
    sedes: dict[str, tuple[str, str]] = {}
    for r in csv.DictReader(io.StringIO(texto), delimiter=";"):
        chave = cnpj_digits(r.get("CNPJ_CIA"))
        ativa = str(r.get("SIT") or "").upper().startswith("ATIVO")
        if chave and (ativa or chave not in sedes):
            sedes[chave] = (normalizar(r.get("MUN")), str(r.get("UF") or "").strip().upper())

    municipios = {(normalizar(m["municipio-nome"]), m["UF-sigla"]): (m["municipio-id"], m["municipio-nome"])
                  for m in json.loads(_baixar(f"{URL_IBGE}/v1/localidades/municipios?view=nivelado"))}
    emissores = json.loads((RAIZ / "data/public/cnpj_emissores.json").read_text(encoding="utf-8"))["tickers"]
    setores = {r["ticker"].replace(".SA", ""): (_limpo(r["SETOR"]), _limpo(r["nome_empresa"]))
               for r in _ler('select ticker, nome_empresa, "SETOR" from public.setores')}

    grupos: dict[str, list[str]] = defaultdict(list)
    for ticker, (cnpj, nome) in emissores.items():
        if eh_acao(ticker, nome):
            grupos[cnpj_digits(cnpj)].append(ticker)
    achados = {c: municipios[sedes[c]] for c in grupos if sedes.get(c) in municipios}
    print("  sede fora da lista do IBGE:", {sedes[c] for c in grupos if c in sedes and c not in achados},
          "| fora da CVM:", sum(c not in sedes for c in grupos))

    def centro(codigo: int) -> tuple[float, float]:
        dado = json.loads(_baixar(f"{URL_IBGE}/v3/malhas/municipios/{codigo}/metadados"))[0]["centroide"]
        return round(float(dado["latitude"]), 2), round(float(dado["longitude"]), 2)

    codigos = sorted({c for c, _ in achados.values()})
    with ThreadPoolExecutor(6) as fila:
        centros = dict(zip(codigos, fila.map(centro, codigos)))

    saida = []
    for cnpj, tickers in grupos.items():
        tickers.sort()
        setor = next((setores[t][0] for t in tickers if setores.get(t, ("",))[0]), "")
        nome = next((setores[t][1] for t in tickers if t in setores and setores[t][1]), emissores[tickers[0]][1])
        lugar = None
        if cnpj in achados:
            cod, cidade = achados[cnpj]
            lugar = (f"{cidade}, {sedes[cnpj][1]}", *centros[cod])
        saida.append({"tickers": tickers, "nome": nome, "setor": setor, "lugar": lugar})
    return saida


def coletar_fiis() -> list[dict]:
    with gzip.open(RAIZ / "data/public/fii_selection_snapshot_v2.json.gz", "rt", encoding="utf-8") as arq:
        universo = sorted({r["ticker"] for r in json.load(arq)["rows"]})
    fundos = {r["ticker"]: r for r in _ler("select * from market.fiis")}
    imoveis: dict[str, list[dict]] = defaultdict(list)
    for r in _ler("select ticker, uf, fonte, updated_at::date::text as dia from market.fii_imoveis"):
        imoveis[r["ticker"]].append(r)
    informes: dict[str, list[dict]] = defaultdict(list)
    for r in _ler("select ticker, exposure_name as uf, exposure_weight as peso, reference_date::text as dia,"
                  " available_at::text as publicado, (metadata_json::json->>'declared_total')::float as total"
                  " from market.fii_exposures"
                  " where exposure_type = 'region' and source = 'cvm_informe_trimestral'"):
        informes[r["ticker"]].append(r)
    hoje = datetime.now(timezone.utc).date().isoformat()
    relatorios = json.loads(RELATORIOS.read_text(encoding="utf-8"))
    for ticker, x in relatorios["imoveis_proprios"].items():
        if _meses_ate(x["mes"], hoje) <= MESES_DO_INFORME:
            imoveis[ticker] += [{"uf": uf, "fonte": "relatório do gestor", "dia": f"{x['mes']}-01"}
                                for uf, n in x["por_estado"].items() for _ in range(n)]
    saida = []
    for ticker in universo:
        ficha, achado = fundos.get(ticker, {}), estados_do_fundo(informes[ticker], imoveis[ticker], hoje)
        if achado is None and ticker in relatorios["fundos"]:
            achado = locais_do_relatorio(relatorios["fundos"][ticker], hoje)
        locais = [(LUGARES_UF[uf], parte) for uf, parte in achado[0]] if achado else []
        saida.append({"tickers": [ticker], "nome": _limpo(ficha.get("nome")) or ticker,
                      "setor": _limpo(ficha.get("segmento")),
                      "lugar": locais[0][0] if locais else None, "locais": locais,
                      "detalhe": achado[1] if achado else None,
                      "tipo": achado[2] if achado and len(achado) > 2 else None})
    return saida


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--so", choices=("eua", "b3", "fiis"), action="append",
                      help="refaz só este mercado e mantém os outros como estão publicados")
    pedidos = args.parse_args().so
    mercados = json.loads(gzip.decompress(DESTINO.read_bytes()))["mercados"] if pedidos else {}
    for chave, fonte, coletar in (
        ("eua", "SEC, endereço comercial (estado ou país)", coletar_eua),
        ("b3", "CVM, município da sede", coletar_b3),
        ("fiis", "CVM, informe trimestral dos fundos; Status Invest e brapi, lista de imóveis; relatórios mensais dos gestores", coletar_fiis),
    ):
        if pedidos and chave not in pedidos:
            continue
        print(chave)
        mercados[chave] = m = montar_mercado(fonte, coletar())
        print(f"  {len(m['empresas'])} com lugar em {len(m['lugares'])} lugares; {len(m['sem_lugar'])} sem;"
              f" {len(m['setores'])} setores")
        maiores = Counter(m["lugares"][e[3]][0] for e in m["empresas"]).most_common(6)
        print("  maiores:", maiores)
    conferir(mercados)
    corpo = {"gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"), "mercados": mercados}
    DESTINO.write_bytes(gzip.compress(
        json.dumps(corpo, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), mtime=0))
    print(f"{DESTINO.name}: {DESTINO.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
