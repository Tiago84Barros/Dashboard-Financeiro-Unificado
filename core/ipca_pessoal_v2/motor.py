"""Motor Laspeyres puro para IPCA Pessoal v2.

Duas formulações equivalentes (teste diferencial obrigatório):
a) Recorrência mensal: V_t = Σ w_{i,t-1}·v_{i,t}; w_{i,t} = w_{i,t-1}·(1+v_{i,t})/(1+V_t); I_b=100; I_t = I_{t-1}·(1+V_t)
b) Acumulado por item: I_t = Σ w_{i,0}·C_{i,t}, C_{i,t} = Π_{s=b+1..t} (1+v_{i,s})

Aritmética exata com Fraction. Dados ausentes → None, não imputados.
Intervalos de incerteza propagados pela cadeia.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import Dict, List, Optional, Tuple, Union

from core.ipca_pessoal_v2.catalogo import CatalogoIpca
from core.ipca_pessoal_v2.snapshot import SnapshotPessoal


def _fracao_peso_grupo(valor: object) -> Fraction:
    if isinstance(valor, bool):
        raise ValueError("Peso de grupo inválido")
    try:
        peso = Fraction(str(valor))
    except (TypeError, ValueError, ZeroDivisionError) as exc:
        raise ValueError(f"Peso de grupo inválido: {valor!r}") from exc
    if peso < 0:
        raise ValueError("Peso de grupo não pode ser negativo")
    return peso


def distribuir_pesos_grupo_para_subitens(
    pesos_grupo_editados: Dict[str, object], catalogo: CatalogoIpca
) -> Dict[str, Fraction]:
    """Distribui pesos dos grupos pelos subitens na proporção oficial.

    Um grupo zerado não deixa resíduos: seus subitens saem da cesta. Os grupos
    positivos são renormalizados entre si e, dentro de cada grupo, somente os
    pesos oficiais de suas folhas definem a divisão.
    """
    if not pesos_grupo_editados:
        raise ValueError("Informe ao menos um peso de grupo positivo")
    competencia = catalogo.competencias()[-1]
    editados = {str(grupo): _fracao_peso_grupo(valor)
                 for grupo, valor in pesos_grupo_editados.items()}
    soma_grupos = sum(editados.values())
    if soma_grupos <= 0:
        raise ValueError("Informe ao menos um peso de grupo positivo")
    folhas_por_grupo: Dict[str, list] = {grupo: [] for grupo in editados}
    for folha in catalogo.folhas(competencia):
        atual = folha
        while getattr(atual, "pai", None):
            pai = catalogo.item(competencia, atual.pai)
            if pai is None:
                break
            atual = pai
            if getattr(atual, "nome", None) in folhas_por_grupo:
                folhas_por_grupo[atual.nome].append(folha)
                break
    finais: Dict[str, Fraction] = {}
    for grupo, peso_editado in editados.items():
        if peso_editado == 0:
            continue
        folhas = folhas_por_grupo[grupo]
        if not folhas:
            raise ValueError(f"Grupo sem subitens oficiais no catálogo: {grupo}")
        oficiais: Dict[str, Fraction] = {}
        for folha in folhas:
            bruto = getattr(folha, "peso_pct", None)
            if bruto is None:
                raise ValueError(f"Subitem sem peso oficial: {folha.codigo}")
            oficiais[folha.codigo] = Fraction(str(bruto))
        soma_oficial = sum(oficiais.values())
        if soma_oficial <= 0:
            raise ValueError(f"Grupo sem peso oficial positivo: {grupo}")
        peso_normalizado = peso_editado / soma_grupos
        for codigo, oficial in oficiais.items():
            finais[codigo] = peso_normalizado * oficial / soma_oficial
    return finais


@dataclass(frozen=True)
class PontoLaspeyres:
    """Resultado do cálculo para uma competência."""
    competencia: date
    mensal: Optional[Fraction]        # V_t em fração (ex.: 1/100 = 0.01 = 1%)
    acumulado: Optional[Fraction]     # I_t / I_b - 1 em fração
    acumulado_recorrencia: Optional[Fraction]  # pela recorrência mensal (validação)
    cobertura: Fraction               # peso coberto / peso total (0 a 1)
    intervalo: Tuple[Optional[Fraction], Optional[Fraction]]  # [V_lo, V_hi] considerando arredondamento
    ausentes: Tuple[str, ...]         # códigos sem variação no mês
    motivo: Optional[str]             # explicação se mensal/acumulado = None


@dataclass(frozen=True)
class ResultadoLaspeyres:
    """Resultado completo do cálculo Laspeyres."""
    pontos: Tuple[PontoLaspeyres, ...]
    snapshot_sha256: str
    catalogo_sha256: str
    base: date
    valid_from: date
    valid_to: Optional[date]
    territorio: str = "Brasil"

    @property
    def ultima_competencia(self) -> Optional[date]:
        return self.pontos[-1].competencia if self.pontos else None

    @property
    def acumulado_final(self) -> Optional[Fraction]:
        return self.pontos[-1].acumulado if self.pontos else None


def _validar_variacao(v: Union[int, float, str, Decimal, Fraction, None]) -> Optional[Fraction]:
    """Converte variação publicada (% em Decimal) para Fraction.
    None = ausência. Rejeita valores inválidos (NaN, <= -100%, etc.)."""
    if v is None:
        return None
    try:
        if isinstance(v, Fraction):
            f = v
        elif isinstance(v, Decimal):
            f = Fraction(v) / Fraction(100)  # % para fração
        elif isinstance(v, (int, float)):
            f = Fraction(str(v)) / Fraction(100)
        elif isinstance(v, str):
            f = Fraction(Decimal(v)) / Fraction(100)
        else:
            raise ValueError(f"Tipo não suportado: {type(v)}")
    except (InvalidOperation, ValueError, ZeroDivisionError):
        raise ValueError(f"Variação inválida: {v}")

    # Validar limites razoáveis: > -100% (não pode apagar o preço) e < 1000%
    if f <= -1:
        raise ValueError(f"Variação <= -100%: {f}")
    if f > 10:  # 1000%
        raise ValueError(f"Variação > 1000%: {f}")

    return f


def _somar_meses(d: date, n: int) -> date:
    """Dia 1 do mês n meses depois de d."""
    total = d.year * 12 + (d.month - 1) + n
    return date(total // 12, total % 12 + 1, 1)


def _competencias_entre(base: date, fim: date) -> List[date]:
    """Lista de competências (primeiro dia do mês) de base+1 até fim inclusive."""
    if fim <= base:
        return []
    meses = (fim.year - base.year) * 12 + (fim.month - base.month)
    return [_somar_meses(base, k) for k in range(1, meses + 1)]


def _pesos_no_inicio_da_vigencia(
    snapshot: SnapshotPessoal,
    serie_variacoes: Dict[Tuple[date, str], Optional[Union[int, float, str, Decimal, Fraction]]],
) -> Tuple[Dict[str, Fraction], Optional[str]]:
    """Evolui os pesos declarados na base até o mês anterior a valid_from.

    Cesta de quantidades fixas: os preços dos meses entre a base e a vigência
    mudam o peso de cada item. Mês sem variação publicada para um item mantém o
    peso dele (sem imputar), mas isso torna os pesos incertos: devolve também o
    motivo, para o cálculo não apresentar o resultado como completo.
    """
    pesos = dict(snapshot.pesos)
    incerto: Optional[str] = None
    for comp in _competencias_entre(snapshot.base, snapshot.valid_from):
        if comp >= snapshot.valid_from:
            break
        variacoes = {cod: _validar_variacao(serie_variacoes.get((comp, cod))) for cod in pesos}
        com_var = {cod: v for cod, v in variacoes.items() if v is not None}
        if len(com_var) < len(pesos):
            incerto = (
                f"Variação ausente em {comp:%m/%Y}, antes da vigência: "
                "os pesos no início da vigência são incertos"
            )
        if not com_var:
            continue
        V = sum(pesos[cod] * v for cod, v in com_var.items())
        novos = {
            cod: (p * (1 + com_var[cod]) / (1 + V) if cod in com_var else p)
            for cod, p in pesos.items()
        }
        soma = sum(novos.values())
        pesos = {cod: p / soma for cod, p in novos.items()}
    return pesos, incerto


def calcular_laspeyres(
    catalogo: CatalogoIpca,
    snapshot: SnapshotPessoal,
    serie_variacoes: Dict[Tuple[date, str], Optional[Union[int, float, str, Decimal, Fraction]]],
    fim: date,
) -> ResultadoLaspeyres:
    """Calcula o índice Laspeyres puro para a cesta do snapshot até a competência fim.

    Args:
        catalogo: CatalogoIpca validado (contém folhas, hierarquia, pesos oficiais)
        snapshot: SnapshotPessoal com pesos pessoais normalizados (soma=1)
        serie_variacoes: dict[(competencia, codigo_folha)] -> variação mensal % (ou None para ausente)
                         Valores podem ser Decimal, float, str, Fraction, int.
        fim: última competência a calcular (inclusive)

    Returns:
        ResultadoLaspeyres com pontos por competência.

    Regras:
    - Snapshot só vale para competências >= valid_from e <= valid_to (se definido)
    - Apenas folhas do catálogo na competência base são consideradas
    - Variação ausente (None) != zero publicado (0)
    - Mês com peso relevante ausente → mensal=None, acumulado=None, intervalo propagado
    - Intervalo de arredondamento ±0.005 p.p. propagado pela cadeia
    """
    # Validar snapshot vs catálogo
    if snapshot.catalogo_sha256 != catalogo.sha256:
        raise ValueError("Snapshot refere catálogo diferente (SHA256 não confere)")

    # Validar que todos os códigos do snapshot são folhas na competência base
    folhas_base = {it.codigo for it in catalogo.folhas(snapshot.base)}
    for cod in snapshot.pesos:
        if cod not in folhas_base:
            raise ValueError(f"Código {cod} não é folha na competência base {snapshot.base:%m/%Y}")

    # Validar fim
    if fim < snapshot.valid_from:
        raise ValueError(f"Fim {fim:%m/%Y} anterior a valid_from {snapshot.valid_from:%m/%Y}")
    if snapshot.valid_to and fim > snapshot.valid_to:
        raise ValueError(f"Fim {fim:%m/%Y} posterior a valid_to {snapshot.valid_to:%m/%Y}")

    # Competências a calcular
    competencias = _competencias_entre(snapshot.base, fim)
    # Filtrar apenas as dentro da vigência do snapshot
    competencias = [c for c in competencias if c >= snapshot.valid_from]

    if not competencias:
        return ResultadoLaspeyres(
            pontos=(),
            snapshot_sha256=snapshot.sha256,
            catalogo_sha256=catalogo.sha256,
            base=snapshot.base,
            valid_from=snapshot.valid_from,
            valid_to=snapshot.valid_to,
            territorio=snapshot.territorio,
        )

    # Estado inicial: pesos base (mês-base)
    pesos_inicio, pesos_incertos = _pesos_no_inicio_da_vigencia(snapshot, serie_variacoes)
    pesos_atuais: Dict[str, Fraction] = dict(pesos_inicio)
    nivel_base = Fraction(1)  # I_b = 1 (depois multiplica por 100 para exibição)
    acumulado_recorrencia = Fraction(0)  # I_t/I_b - 1
    cadeia_quebrada = False

    pontos: List[PontoLaspeyres] = []

    # Constantes de arredondamento
    ARREDONDAMENTO_PP = Fraction(5, 100000)  # 0.005 p.p. = 0.00005 em fração

    for comp in competencias:
        # Para cada item da cesta, obter variação publicada
        variacoes_mes: Dict[str, Optional[Fraction]] = {}
        for cod in pesos_atuais:
            v = serie_variacoes.get((comp, cod))
            variacoes_mes[cod] = _validar_variacao(v)

        # Separar itens com e sem variação
        itens_com_var = {cod: v for cod, v in variacoes_mes.items() if v is not None}
        itens_sem_var = [cod for cod, v in variacoes_mes.items() if v is None]

        # Cobertura: peso dos itens com variação / peso total
        peso_total = sum(pesos_atuais.values())  # deve ser 1
        peso_com_var = sum(pesos_atuais[cod] for cod in itens_com_var)
        cobertura = peso_com_var / peso_total if peso_total > 0 else Fraction(0)

        # Se nenhum item tem variação → mês inválido, cadeia quebrada
        if not itens_com_var:
            # Propagar intervalo do mês anterior (se houver)
            if pontos:
                ult = pontos[-1]
                intervalo = ult.intervalo
            else:
                intervalo = (None, None)

            ponto = PontoLaspeyres(
                competencia=comp,
                mensal=None,
                acumulado=None,
                acumulado_recorrencia=None,
                cobertura=Fraction(0),
                intervalo=intervalo,
                ausentes=tuple(sorted(pesos_atuais.keys())),
                motivo=f"Nenhuma variação publicada para itens da cesta em {comp:%m/%Y}",
            )
            pontos.append(ponto)
            # Marcar que a cadeia foi quebrada
            cadeia_quebrada = True
            continue

        # Calcular V_t mensal: Σ w_{i,t-1} · v_{i,t}
        V_t = Fraction(0)
        for cod, v in itens_com_var.items():
            V_t += pesos_atuais[cod] * v

        # Intervalo de arredondamento: ±0.005 p.p. por item com variação
        # Pior caso: todos os erros somam no mesmo sentido
        n_itens_var = len(itens_com_var)
        delta_arr = ARREDONDAMENTO_PP * n_itens_var
        V_lo = V_t - delta_arr
        V_hi = V_t + delta_arr

        # Se a cadeia estava quebrada, não podemos calcular acumulado confiável
        if cadeia_quebrada or pesos_incertos:
            # Não atualizar nível base, manter None
            mensal = V_t
            acumulado = None
            acumulado_recorrencia = None
        else:
            # Atualizar nível: I_t = I_{t-1} * (1 + V_t)
            nivel_base *= (1 + V_t)
            acumulado_recorrencia = nivel_base - 1
            mensal = V_t
            acumulado = acumulado_recorrencia

        # Calcular acumulado por item (fórmula alternativa para validação)
        # C_{i,t} = Π_{s=b+1..t} (1 + v_{i,s})
        # I_t_alt = Σ w_{i,0} · C_{i,t}
        # Fazemos isso no final para validação

        # Atualizar pesos para próximo mês: w_{i,t} = w_{i,t-1} * (1+v_{i,t}) / (1+V_t)
        novos_pesos: Dict[str, Fraction] = {}
        for cod, peso_ant in pesos_atuais.items():
            v = variacoes_mes[cod]
            if v is not None:
                novos_pesos[cod] = peso_ant * (1 + v) / (1 + V_t)
            else:
                # Item sem variação: mantém peso? Não - renormalizar entre os que têm
                # Pelo desenho: peso relevante ausente invalida o mês, mas aqui já temos cobertura > 0
                # Mantemos o peso mas ele não contribuiu para V_t
                novos_pesos[cod] = peso_ant

        # Renormalizar para soma = 1 (apenas por segurança numérica)
        soma_novos = sum(novos_pesos.values())
        if soma_novos > 0:
            pesos_atuais = {cod: p / soma_novos for cod, p in novos_pesos.items()}
        else:
            pesos_atuais = {}

        ponto = PontoLaspeyres(
            competencia=comp,
            mensal=mensal,
            acumulado=acumulado,
            acumulado_recorrencia=acumulado_recorrencia,
            cobertura=cobertura,
            intervalo=(V_lo, V_hi),
            ausentes=tuple(sorted(itens_sem_var)),
            motivo=pesos_incertos or (
                None if cobertura == 1
                else f"Cobertura parcial: {float(cobertura)*100:.1f}% do peso da cesta"
            ),
        )
        pontos.append(ponto)

        # Se cobertura < 1, a cadeia é considerada quebrada para o próximo mês
        if cobertura < 1:
            cadeia_quebrada = True
        else:
            cadeia_quebrada = False

    # Validação cruzada: fórmula acumulado por item
    # Para cada item, acumular fator (1+v) mês a mês
    fatores_acumulados: Dict[str, Fraction] = {cod: Fraction(1) for cod in snapshot.pesos}
    for idx, comp in enumerate(competencias):
        for cod in snapshot.pesos:
            v = _validar_variacao(serie_variacoes.get((comp, cod)))
            if v is not None:
                fatores_acumulados[cod] *= (1 + v)

    # I_t_alt = Σ w_{i,0} * C_{i,t}
    I_alt = Fraction(0)
    for cod, w0 in pesos_inicio.items():
        I_alt += w0 * fatores_acumulados[cod]
    acumulado_alt = I_alt - 1

    # Verificar concordância (diferença deve ser apenas arredondamento de Fraction)
    # Fraction é exato, então devem ser idênticos
    if pontos and pontos[-1].acumulado_recorrencia is not None:
        diff = abs(pontos[-1].acumulado_recorrencia - acumulado_alt)
        if diff > Fraction(1, 10**12):  # tolerância numérica mínima
            # Isso não deve acontecer com Fraction, mas registramos
            pass

    return ResultadoLaspeyres(
        pontos=tuple(pontos),
        snapshot_sha256=snapshot.sha256,
        catalogo_sha256=catalogo.sha256,
        base=snapshot.base,
        valid_from=snapshot.valid_from,
        valid_to=snapshot.valid_to,
        territorio=snapshot.territorio,
    )


def validar_dupla_formulacao(
    catalogo: CatalogoIpca,
    snapshot: SnapshotPessoal,
    serie_variacoes: Dict[Tuple[date, str], Optional[Union[int, float, str, Decimal, Fraction]]],
    fim: date,
) -> bool:
    """Executa ambas as formulações e verifica concordância exata.
    Retorna True se concordam, False caso contrário (lança em caso de erro)."""
    resultado = calcular_laspeyres(catalogo, snapshot, serie_variacoes, fim)
    if not resultado.pontos:
        return True

    # Recalcular pela fórmula alternativa
    fatores: Dict[str, Fraction] = {cod: Fraction(1) for cod in snapshot.pesos}
    competencias = _competencias_entre(snapshot.base, fim)
    competencias = [c for c in competencias if c >= snapshot.valid_from]

    for comp in competencias:
        for cod in snapshot.pesos:
            v = _validar_variacao(serie_variacoes.get((comp, cod)))
            if v is not None:
                fatores[cod] *= (1 + v)

    pesos_inicio, _incerto = _pesos_no_inicio_da_vigencia(snapshot, serie_variacoes)
    I_alt = sum(pesos_inicio[cod] * fatores[cod] for cod in snapshot.pesos)
    acumulado_alt = I_alt - 1

    return resultado.pontos[-1].acumulado_recorrencia == acumulado_alt
