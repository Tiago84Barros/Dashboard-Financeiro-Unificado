"""Gera ``web/src/kit/globo/mundo.json``: contornos e máscara de terra do globo.

Entradas públicas: Natural Earth (pacote npm ``world-atlas``), Censo dos EUA
(``us-atlas``) e malhas do IBGE. Só precisa rodar de novo para mudar o desenho.

Uso: ``python scripts/gerar_globo_mundo.py <pasta node_modules com world-atlas e us-atlas>``
"""
from __future__ import annotations

import base64
import gzip
import json
import math
import sys
import urllib.request
from pathlib import Path

ESCALA = 20  # 1 unidade = 0,05 grau
DESTINO = Path(__file__).resolve().parents[1] / "web/src/kit/globo/mundo.json"
URL_UF = ("https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR?intrarregiao=UF"
          "&qualidade=minima&formato=application/vnd.geo+json")
Ponto = tuple[float, float]


def arcos(topo: dict) -> list[list[Ponto]]:
    (sx, sy), (tx, ty) = topo["transform"]["scale"], topo["transform"]["translate"]
    saida = []
    for arco in topo["arcs"]:
        x = y = 0
        linha = []
        for dx, dy in arco:
            x, y = x + dx, y + dy
            linha.append((x * sx + tx, y * sy + ty))
        saida.append(linha)
    return saida


def aneis(geometria: dict, linhas: list[list[Ponto]]) -> list[list[Ponto]]:
    poligonos = [geometria["arcs"]] if geometria["type"] == "Polygon" else geometria["arcs"]
    return [[p for i in anel for p in (linhas[i] if i >= 0 else linhas[~i][::-1])]
            for pol in poligonos for anel in pol]


def simplificar(linha: list[Ponto], tolerancia: float) -> list[Ponto]:
    """Douglas-Peucker."""
    if len(linha) < 3:
        return linha
    (x0, y0), (x1, y1) = linha[0], linha[-1]
    base = math.hypot(x1 - x0, y1 - y0)
    def longe(p: Ponto) -> float:
        if base == 0:
            return math.hypot(p[0] - x0, p[1] - y0)
        return abs((x1 - x0) * (y0 - p[1]) - (x0 - p[0]) * (y1 - y0)) / base
    i = max(range(1, len(linha) - 1), key=lambda k: longe(linha[k]))
    if longe(linha[i]) <= tolerancia:
        return [linha[0], linha[-1]]
    return simplificar(linha[:i + 1], tolerancia)[:-1] + simplificar(linha[i:], tolerancia)


def compactar(linhas: list[list[Ponto]]) -> list[list[int]]:
    saida = []
    for linha in linhas:
        atual, plano = (0, 0), []
        for p in linha:
            q = (round(p[0] * ESCALA), round(p[1] * ESCALA))
            if not plano or q != atual:
                plano += [q[0] - atual[0], q[1] - atual[1]]
                atual = q
        if len(plano) >= 4:
            saida.append(plano)
    return saida


def desenrolar(anel: list[Ponto]) -> list[Ponto]:
    """Anel que cruza a linha de data (Fiji) vira contínuo, passando de 180 graus."""
    saida = [anel[0]]
    for x, y in anel[1:]:
        saida.append((x - 360 * round((x - saida[-1][0]) / 360), y))
    if abs(saida[-1][0] - saida[0][0]) > 180:  # dá a volta no polo (Antártida)
        saida += [(saida[-1][0], -90.0), (saida[0][0], -90.0)]
    return saida


def mascara(poligonos: list[list[Ponto]]) -> str:
    """Grade de 1 grau, 360 x 180 bits, de norte a sul e de oeste a leste."""
    bits = bytearray(360 * 180 // 8)
    poligonos = [desenrolar(a) for a in poligonos]
    for linha in range(180):
        lat = 89.5 - linha + 1e-7
        cruza = sorted(x0 + (lat - y0) * (x1 - x0) / (y1 - y0)
                       for anel in poligonos
                       for (x0, y0), (x1, y1) in zip(anel, anel[1:] + anel[:1])
                       if (y0 > lat) != (y1 > lat))
        for a, b in zip(cruza[::2], cruza[1::2]):
            for coluna in range(360):
                if any(a <= coluna - 179.5 + volta < b for volta in (-360, 0, 360)):
                    bits[(linha * 360 + coluna) // 8] |= 1 << ((linha * 360 + coluna) % 8)
    return base64.b64encode(bytes(bits)).decode()


def main() -> None:
    base = Path(sys.argv[1])
    paises = json.loads((base / "world-atlas/countries-110m.json").read_text(encoding="utf-8"))
    linhas = arcos(paises)
    formas = {g["properties"]["name"]: aneis(g, linhas)
              for g in paises["objects"]["countries"]["geometries"]}
    estados = json.loads((base / "us-atlas/states-10m.json").read_text(encoding="utf-8"))
    uso: dict[int, int] = {}
    for g in estados["objects"]["states"]["geometries"]:
        for i in (i for pol in ([g["arcs"]] if g["type"] == "Polygon" else g["arcs"]) for anel in pol for i in anel):
            uso[i if i >= 0 else ~i] = uso.get(i if i >= 0 else ~i, 0) + 1
    divisas = [a for i, a in enumerate(arcos(estados)) if uso.get(i, 0) > 1]

    corpo = urllib.request.urlopen(URL_UF, timeout=60).read()
    ufs = json.loads(gzip.decompress(corpo) if corpo[:2] == b"\x1f\x8b" else corpo)
    contornos = []
    for f in ufs["features"]:
        g = f["geometry"]
        for pol in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
            anel = [tuple(p[:2]) for p in pol[0]]
            meio = len(anel) // 2
            contornos += [anel[:meio + 1], anel[meio:]]

    saida = {
        "fontes": "Natural Earth (world-atlas), US Census (us-atlas), IBGE",
        "escala": ESCALA,
        "terra": mascara([a for f in formas.values() for a in f]),
        "eua": mascara(formas["United States of America"]),
        "brasil": mascara(formas["Brazil"]),
        "contornos": compactar(linhas),
        "divisas_eua": compactar([simplificar(a, 0.12) for a in divisas]),
        "divisas_brasil": compactar([simplificar(a, 0.15) for a in contornos]),
    }
    DESTINO.write_text(json.dumps(saida, separators=(",", ":"), ensure_ascii=False) + "\n",
                       encoding="utf-8", newline="\n")
    print({k: len(str(v)) for k, v in saida.items()}, DESTINO.stat().st_size)


if __name__ == "__main__":
    main()
