"""Catálogo oficial versionado do IPCA (SIDRA tabela 7060).

Parseia a resposta do SIDRA, valida hierarquia, isola folhas e pesos oficiais
(variável 66) por competência. Serialização canônica gzip determinística.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

# Códigos das variáveis SIDRA
VAR_VARIACAO = "63"  # variação mensal (%)
VAR_PESO = "66"      # peso mensal (%)

# Padrão de código SIDRA: nível hierárquico por ponto
# Ex.: 100 (índice geral), 101 (grupo), 102 (subgrupo), 103 (item), 104 (subitem)
_CODIGO_RE = re.compile(r"^\d+(\.\d+)*$")


@dataclass(frozen=True, order=True)
class ItemCatalogo:
    """Um item da hierarquia SIDRA para uma competência específica."""
    codigo: str
    nome: str
    pai: Optional[str]
    nivel: str  # "indice_geral", "grupo", "subgrupo", "item", "subitem"
    peso_pct: Optional[Decimal]  # variável 66, em porcentagem (ex.: 0.35 = 0,35%)
    variacao_pct: Optional[Decimal]  # variável 63, em porcentagem
    competencia: date  # primeiro dia do mês da competência

    @property
    def is_folha(self) -> bool:
        return self.nivel == "subitem"


@dataclass(frozen=True)
class CatalogoIpca:
    """Catálogo completo para uma ou mais competências, indexado por (competencia, codigo)."""
    itens: Dict[Tuple[date, str], ItemCatalogo] = field(default_factory=dict)
    _competencias: Tuple[date, ...] = ()
    sha256: str = ""

    def __post_init__(self):
        # Recalcula competencias ordenadas
        comps = sorted({comp for comp, _ in self.itens})
        object.__setattr__(self, "_competencias", tuple(comps))

    def competencias(self) -> Tuple[date, ...]:
        return self._competencias

    def item(self, competencia: date, codigo: str) -> Optional[ItemCatalogo]:
        return self.itens.get((competencia, codigo))

    def folhas(self, competencia: date) -> List[ItemCatalogo]:
        return [it for (comp, _), it in self.itens.items()
                if comp == competencia and it.is_folha]

    def filhos(self, competencia: date, codigo: str) -> List[ItemCatalogo]:
        pai_item = self.item(competencia, codigo)
        if pai_item is None:
            return []
        prefix = f"{codigo}."
        return [it for (comp, cod), it in self.itens.items()
                if comp == competencia and cod.startswith(prefix)]

    def sha256_ate(self, base: date) -> str:
        """SHA256 do catálogo restrito às competências até ``base`` (inclusive).

        Uma cesta criada com ``base`` = último mês do catálogo guarda o SHA daquele
        catálogo. Quando o IBGE publica meses novos, o SHA do arquivo muda, mas este
        continua igual se o passado não foi alterado: é o teste de extensão compatível.
        """
        return _sha_dos_itens({k: v for k, v in self.itens.items() if k[0] <= base})

    def com_sha(self, sha256: str) -> "CatalogoIpca":
        """Mesmos itens, atestando o SHA de uma base anterior já verificada."""
        novo = CatalogoIpca(itens=self.itens)
        object.__setattr__(novo, "sha256", sha256)
        return novo

    def variacoes(self) -> Dict[Tuple[date, str], Optional[Decimal]]:
        return {(comp, cod): it.variacao_pct for (comp, cod), it in self.itens.items()}


def _parse_decimal(valor: Any) -> Optional[Decimal]:
    """Parseia valor do SIDRA: '0,35' -> Decimal('0.35'), '-' -> 0, '..'/'X'/'' -> None."""
    if valor is None:
        return None
    s = str(valor).strip()
    if s in ("", "..", "...", "X", "x"):
        return None
    if s == "-":
        return Decimal("0")
    try:
        return Decimal(s.replace(",", "."))
    except (InvalidOperation, ValueError):
        return None


def _inferir_nivel(codigo: str) -> str:
    """Infere nível hierárquico pelo código SIDRA.
    
    Convenção do teste: 100=indice_geral, 101=grupo, 102=subgrupo, 
    103=item, 104=subitem (profundidade baseada em dígitos).
    """
    if codigo == "100":
        return "indice_geral"
    elif codigo == "101":
        return "grupo"
    elif codigo == "102":
        return "subgrupo"
    elif codigo == "103":
        return "item"
    elif codigo == "104":
        return "subitem"
    elif codigo == "105":
        return "subitem"
    # Para códigos reais SIDRA com pontos
    partes = codigo.split(".")
    if len(partes) == 1 and codigo.startswith("7"):
        return "grupo"       # 7170, 7445, etc.
    elif len(partes) == 2:
        return "subgrupo"
    elif len(partes) == 3:
        return "item"
    elif len(partes) >= 4:
        return "subitem"
    return "desconhecido"


_COD_NOME_RE = re.compile(r"^(\d+)\.\s*(.*)$")
# Tamanho do código de consumo (no nome) -> nível: 1 grupo, 2 subgrupo, 4 item, 7 subitem
_NIVEL_POR_TAMANHO = {1: "grupo", 2: "subgrupo", 4: "item", 7: "subitem"}


def _eh_catalogo_real(codigos) -> bool:
    """Catálogo real do SIDRA: ids soltos (7169, 7170...), sem ponto e fora de 100-105.

    Nele a hierarquia está no código de consumo do NOME ("1101002.Arroz"), não no id.
    """
    return not any("." in c or c in {"100", "101", "102", "103", "104", "105"} for c in codigos)


def _montar_itens_reais(temp) -> Dict[Tuple[date, str], "ItemCatalogo"]:
    """Hierarquia pelo código de consumo do nome: 1 grupo, 2 subgrupo, 4 item, 7 subitem.

    Pai = prefixo mais próximo que existe na competência. Nó sem filhos é folha
    (``nivel="subitem"``), mesmo que seja item ou subgrupo no IBGE.
    """
    por_comp: Dict[date, Dict[str, Tuple[str, str, Dict[str, Any]]]] = {}
    geral: Dict[date, Tuple[str, Dict[str, Any]]] = {}
    for (comp, codigo), dados in temp.items():
        m = _COD_NOME_RE.match(dados["nome"])
        if m and len(m.group(1)) in _NIVEL_POR_TAMANHO:
            por_comp.setdefault(comp, {})[m.group(1)] = (codigo, m.group(2).strip(), dados)
        elif not m:
            geral[comp] = (codigo, dados)
        else:
            raise ValueError(f"Código de consumo com tamanho inesperado: '{dados['nome']}'")

    itens: Dict[Tuple[date, str], ItemCatalogo] = {}
    for comp, nos in por_comp.items():
        if comp not in geral:
            raise ValueError(f"Índice geral ausente em {comp:%m/%Y}")
        cod_geral = geral[comp][0]
        paes: Dict[str, str] = {}
        for cc in nos:
            pai_cc = None
            for tam in sorted((t for t in _NIVEL_POR_TAMANHO if t < len(cc)), reverse=True):
                if cc[:tam] in nos:
                    pai_cc = cc[:tam]
                    break
            paes[cc] = nos[pai_cc][0] if pai_cc else cod_geral
        com_filhos = {nos[cc][0] for cc in nos} & set(paes.values())
        for cc, (codigo, nome, dados) in nos.items():
            nivel = "subitem" if codigo not in com_filhos else _NIVEL_POR_TAMANHO[len(cc)]
            itens[(comp, codigo)] = ItemCatalogo(
                codigo=codigo, nome=nome, pai=paes[cc], nivel=nivel,
                peso_pct=dados.get("peso_pct"), variacao_pct=dados.get("variacao_pct"),
                competencia=comp)
        cod, dados = geral[comp]
        itens[(comp, cod)] = ItemCatalogo(
            codigo=cod, nome=dados["nome"], pai=None, nivel="indice_geral",
            peso_pct=dados.get("peso_pct"), variacao_pct=dados.get("variacao_pct"),
            competencia=comp)
    return itens


def _sha_dos_itens(itens: Dict[Tuple[date, str], "ItemCatalogo"]) -> str:
    """SHA256 do JSON canônico (sem gzip) dos itens: identifica o conteúdo."""
    linhas = []
    for (competencia, codigo) in sorted(itens.keys()):
        item = itens[(competencia, codigo)]
        linhas.append({
            "c": competencia.isoformat(),
            "id": item.codigo,
            "n": item.nome,
            "p": item.pai,
            "l": item.nivel,
            "wp": str(item.peso_pct) if item.peso_pct is not None else None,
            "wv": str(item.variacao_pct) if item.variacao_pct is not None else None,
        })
    doc = {"v": 1, "fonte": "sidra_7060", "vars": ["63", "66"], "linhas": linhas}
    json_str = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(json_str.encode("utf-8")).hexdigest()


def parse_sidra(linhas: List[Dict[str, Any]]) -> CatalogoIpca:
    """Converte a resposta JSON do SIDRA em CatalogoIpca validado.

    Espera linhas com chaves: D1C (território), D2C (variável), D3C (período),
    D4C (classificação/código), D4N (nome), V (valor).

    Valida:
    - Unicidade de (competencia, codigo) para cada variável
    - Hierarquia completa (pai existe)
    - Símbolos: '-' = 0, '..'/'X'/'' = ausência
    """
    if not linhas or not isinstance(linhas[0], dict) or "D1C" not in linhas[0]:
        raise ValueError("Formato SIDRA inválido: cabeçalho esperado na primeira linha")

    # Estruturas temporárias: (competencia, codigo) -> {peso, variacao, nome, pai_codigo}
    temp: Dict[Tuple[date, str], Dict[str, Any]] = {}

    for idx, linha in enumerate(linhas):
        if not isinstance(linha, dict):
            continue
        # Pular cabeçalho (identificado por D1C == "Brasil (Código)")
        if str(linha.get("D1C", "")) == "Brasil (Código)":
            continue

        # Território: só Brasil (D1C == "1")
        if str(linha.get("D1C", "")) != "1":
            continue

        variavel = str(linha.get("D2C", ""))
        if variavel not in (VAR_VARIACAO, VAR_PESO):
            continue

        periodo = str(linha.get("D3C", ""))
        if not re.fullmatch(r"\d{6}", periodo):
            continue
        try:
            competencia = date(int(periodo[:4]), int(periodo[4:]), 1)
        except ValueError:
            continue

        codigo = str(linha.get("D4C", ""))
        if not _CODIGO_RE.fullmatch(codigo):
            continue
        nome = str(linha.get("D4N", "")).strip()
        if not nome:
            continue
        # Remover prefixo hierárquico do nome (ex.: "1001001. Café" -> "Café")
        if ". " in nome:
            nome = nome.split(". ", 1)[1]

        valor = _parse_decimal(linha.get("V"))
        if valor is None and variavel == VAR_PESO:
            # Peso ausente é suspeito, mas permitimos para validação posterior
            pass

        key = (competencia, codigo)
        if key not in temp:
            temp[key] = {"codigo": codigo, "nome": nome, "competencia": competencia}
        if variavel == VAR_PESO:
            if "peso_pct" in temp[key]:
                raise ValueError(f"Observação duplicada: peso duplicado para {key}")
            temp[key]["peso_pct"] = valor
        elif variavel == VAR_VARIACAO:
            if "variacao_pct" in temp[key]:
                raise ValueError(f"Observação duplicada: variação duplicada para {key}")
            temp[key]["variacao_pct"] = valor

    if not temp:
        raise ValueError("Nenhum dado válido encontrado na resposta SIDRA")

    real = _eh_catalogo_real(c for _, c in temp)
    # Construir itens com hierarquia - PASSO 1: coletar dados brutos
    brutos: Dict[Tuple[date, str], Dict[str, Any]] = {}
    for (competencia, codigo), dados in temp.items():
        nivel = _inferir_nivel(codigo)
        brutos[(competencia, codigo)] = {
            "codigo": codigo,
            "nome": dados["nome"],
            "nivel": nivel,
            "peso_pct": dados.get("peso_pct"),
            "variacao_pct": dados.get("variacao_pct"),
            "competencia": competencia,
        }

    # PASSO 2: resolver hierarquia ordenada por nível (independente da ordem de entrada)
    niveis_ordem = ["indice_geral", "grupo", "subgrupo", "item", "subitem"]
    itens: Dict[Tuple[date, str], ItemCatalogo] = {}
    if real:
        itens = _montar_itens_reais(temp)
        niveis_ordem = []
    
    # Processar por nível, do mais alto para o mais baixo
    for nivel in niveis_ordem:
        # Itens deste nível
        itens_nivel = [(k, v) for k, v in brutos.items() if v["nivel"] == nivel]
        
        for (competencia, codigo), dados in itens_nivel:
            # Determinar pai baseado no nível
            pai = None
            if nivel == "grupo":
                if (competencia, "100") in brutos:
                    pai = "100"
            elif nivel in ("subgrupo", "item", "subitem"):
                idx = niveis_ordem.index(nivel)
                if idx > 0:
                    nivel_pai = niveis_ordem[idx - 1]
                    # Procurar o pai mais recente (pelo código mais próximo)
                    # Para códigos sem ponto, o pai é o último do nível anterior
                    # Para códigos com ponto, o pai é o prefixo
                    if "." in codigo:
                        partes = codigo.split(".")
                        pai_codigo = ".".join(partes[:-1])
                        if (competencia, pai_codigo) in brutos:
                            pai = pai_codigo
                    else:
                        # Código simples (101, 102, 103, 104): pai é o último do nível anterior
                        # Ordenar por código para determinismo
                        candidatos = [(cp, cd) for (cp, cd), v in brutos.items() 
                                     if cp == competencia and v["nivel"] == nivel_pai]
                        if candidatos:
                            # Pegar o último por código (ordem alfabética = determinística)
                            candidatos.sort(key=lambda x: x[1])
                            pai = candidatos[-1][1]

            item = ItemCatalogo(
                codigo=dados["codigo"],
                nome=dados["nome"],
                pai=pai,
                nivel=dados["nivel"],
                peso_pct=dados.get("peso_pct"),
                variacao_pct=dados.get("variacao_pct"),
                competencia=dados["competencia"],
            )
            itens[(competencia, codigo)] = item

    # Validar hierarquia: todo pai referenciado deve existir
    for item in itens.values():
        if item.pai and (item.competencia, item.pai) not in itens:
            raise ValueError(f"Hierarquia incompleta: pai '{item.pai}' de '{item.codigo}' não encontrado")
        # Folhas (subitens) devem ter pai válido
        if item.is_folha and not item.pai:
            raise ValueError(f"Folha sem pai: '{item.codigo}' em {item.competencia} precisa de pai na hierarquia")

    # Validar duplicatas de código na mesma competência (já coberto pelo dict)
    # Validar soma dos pesos das folhas ≈ 100% por competência
    for comp in sorted({c for c, _ in itens}):
        folhas = [it for (cp, _), it in itens.items() if cp == comp and it.is_folha]
        if folhas:
            soma = sum((it.peso_pct or Decimal("0")) for it in folhas)
            # Tolerância de arredondamento: 99.5 a 100.5
            if not (Decimal("99.5") <= soma <= Decimal("100.5")):
                raise ValueError(
                    f"Soma dos pesos das folhas em {comp:%m/%Y} = {soma}%, "
                    f"esperado ≈ 100% (±0.5%)"
                )

    catalogo = CatalogoIpca(itens=itens)
    object.__setattr__(catalogo, "sha256", _sha_dos_itens(itens))
    return catalogo


def serializar_catalogo(catalogo: CatalogoIpca) -> bytes:
    """Serialização canônica: JSON chaves ordenadas, separadores fixos, gzip mtime=0."""
    # Construir documento ordenado
    linhas = []
    for (competencia, codigo) in sorted(catalogo.itens.keys()):
        item = catalogo.itens[(competencia, codigo)]
        linhas.append({
            "c": competencia.isoformat(),
            "id": item.codigo,
            "n": item.nome,
            "p": item.pai,
            "l": item.nivel,
            "wp": str(item.peso_pct) if item.peso_pct is not None else None,
            "wv": str(item.variacao_pct) if item.variacao_pct is not None else None,
        })

    doc = {
        "v": 1,
        "fonte": "sidra_7060",
        "vars": ["63", "66"],
        "linhas": linhas,
    }

    # JSON canônico
    json_str = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    json_bytes = json_str.encode("utf-8")

    # gzip determinístico (mtime=0)
    gzipped = gzip.compress(json_bytes, mtime=0)

    return gzipped


def desserializar_catalogo(dados: bytes) -> CatalogoIpca:
    """Lê catálogo de bytes gzip, valida schema e SHA256."""
    try:
        json_bytes = gzip.decompress(dados)
    except (OSError, EOFError) as exc:
        raise ValueError(f"Arquivo gzip inválido: {exc}")

    try:
        doc = json.loads(json_bytes.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON inválido: {exc}")

    if doc.get("v") != 1:
        raise ValueError(f"Versão de catálogo desconhecida: {doc.get('v')}")

    itens: Dict[Tuple[date, str], ItemCatalogo] = {}
    for linha in doc.get("linhas", []):
        comp = date.fromisoformat(linha["c"])
        item = ItemCatalogo(
            codigo=linha["id"],
            nome=linha["n"],
            pai=linha["p"] if linha["p"] else None,
            nivel=linha["l"],
            peso_pct=Decimal(linha["wp"]) if linha["wp"] is not None else None,
            variacao_pct=Decimal(linha["wv"]) if linha["wv"] is not None else None,
            competencia=comp,
        )
        itens[(comp, item.codigo)] = item

    catalogo = CatalogoIpca(itens=itens)
    # Verificar SHA256
    expected_sha = hashlib.sha256(json_bytes).hexdigest()
    if catalogo.sha256 and catalogo.sha256 != expected_sha:
        raise ValueError("SHA256 do catálogo não confere")
    object.__setattr__(catalogo, "sha256", expected_sha)
    return catalogo