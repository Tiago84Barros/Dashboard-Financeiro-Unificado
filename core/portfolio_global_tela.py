"""Núcleo da tela Portfólio Global: o que o Streamlit e a web mostram igual.

A tela do Streamlit (``views/portfolio_global.py``) e a rota da web
(``api/portfolio_global_payload.py``) usam estas funções — uma cópia só de
cada regra de exibição: mensagens de estado vazio, rótulos, Top-N, a
ordem da composição por classe e o texto de cada cartão.

``montar_leitura`` monta a parte de leitura da etapa 4h1 da web
(concentração, Top-N, métricas, qualidade e composição). Ela não grava
nada: os avisos e os detalhes técnicos que o Streamlit registra na fila de
lacunas voltam nas listas ``avisos`` e ``detalhes``, com o mesmo texto.

Sem Streamlit aqui: este módulo precisa importar fora de um script.
"""
from __future__ import annotations

import math
from collections.abc import Callable

import pandas as pd

from core.estrategia import carteira_referencia as referencia
from core.global_portfolio import concentration, metrics
from core.global_portfolio.aggregate import classes_sem_posicao, montar_posicoes
from core.global_portfolio.taxonomy import ROTULOS, nao_mapeados
from core.market_companies import us_logo_url
from core.portfolio.registry import asset_classes, get_spec

MSG_SEM_SNAPSHOT = (
    "Nenhum snapshot encontrado. Rode o schema 049 no Supabase e depois "
    "`python -m scripts.backfill_portfolio_snapshots --apply`."
)
MSG_SEM_ALVO = "Defina a alocação-alvo por classe para consolidar o patrimônio."
MSG_FALHA_AO_CARREGAR = (
    "Não foi possível conectar ao banco de dados. Tente novamente em instantes."
)
MSG_INDISPONIVEL = "Esta análise não está disponível no momento."

# Tamanhos de Top-N exibidos na concentracao acumulada (ordem de exibicao).
_TOP_NS_CANDIDATOS: tuple[int, ...] = (1, 3, 5, 10)

# Fallback deliberado de core/market_companies.py::translate_us_sector quando
# a fonte (SEC/SIC) nao tras setor determinavel para a empresa. Nao e uma
# lacuna do nosso mapa — e o proprio dado de origem dizendo "nao sei" — entao
# fica fora do aviso de "sem mapeamento canonico" (ver setores_sem_mapa).
_US_SETOR_INDETERMINADO = "Outros setores"

# undefined_table no Postgres (SQLSTATE); ver
# https://www.postgresql.org/docs/current/errcodes-appendix.html
_PGCODE_TABELA_AUSENTE = "42P01"

# SQLite nao tem codigo de erro estruturado: "no such table" e o unico sinal.
# "does not exist" sozinho e ambiguo demais (aparece em erros de coluna, de
# funcao etc.); exigir "relation" junto restringe ao caso de tabela.
_MARCAS_TABELA_AUSENTE = ("no such table",)

_B3_LOGO_CDN = "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones"

AJUDA_EFETIVO = "Número de posições iguais que teria a mesma concentração (1/HHI)."
AJUDA_GINI = (
    "0 = todas as posições têm o mesmo peso; perto de 1 = "
    "patrimônio concentrado em poucas posições."
)
NOTA_METRICAS = (
    "O P/L e o P/VP agregados usam **earnings yield ponderado**, invertido ao final. "
    "A média aritmética de múltiplos é matematicamente incorreta e distorce para cima "
    "quando há empresa de lucro pequeno."
)
NOTA_QUALIDADE = (
    "Não existe um número único de qualidade para o patrimônio: score B3, score "
    "americano e score FII vêm de metodologias e escalas diferentes, e agregá-los "
    "produziria um valor sem significado."
)
SEM_SCORE = "Sem score disponível nas posições."

# Fatias de uma pizza da visão geral; o resto entra somado em "Demais".
MAX_FATIAS = 7

# (id, título, dimensão do resumo, cor) dos cartões de concentração.
CARTOES_CONCENTRACAO: tuple[tuple[str, str, str, str], ...] = (
    ("posicoes", "Posições efetivas", "symbol", "#5B8DEF"),
    ("setores", "Setores efetivos", "sector", "#38BDF8"),
    ("paises", "Países efetivos", "country", "#34D399"),
    ("classes", "Classes efetivas", "asset_class", "#FBBF24"),
)
_ROTULOS_TOP = {1: "Top 1", 3: "Top 3", 5: "Top 5", 10: "Top 10"}


# ── carga e estados vazios ──────────────────────────────────────────────────

def carregar_snapshots(carregar: Callable[[str], dict]) -> dict[str, dict[str, dict]]:
    """Snapshots do modelo ativo de cada classe registrada.

    ``carregar`` é o leitor de uma classe (``load_active_snapshots`` com o
    engine e o dono já resolvidos por quem chama).
    """
    return {classe: carregar(classe) for classe in asset_classes()}


def estado_vazio(snapshots: dict, alvos: dict) -> str | None:
    """Mensagem a exibir quando nao ha o que consolidar, ou None."""
    if not any(snapshots.get(c) for c in snapshots):
        return MSG_SEM_SNAPSHOT
    if not alvos:
        return MSG_SEM_ALVO
    return None


def e_erro_de_tabela_ausente(exc: Exception) -> bool:
    """True quando a excecao representa uma tabela/relacao inexistente.

    Nao usa o tipo da excecao SQLAlchemy (ProgrammingError/OperationalError)
    como sinal: no psycopg2, OperationalError e a categoria de falha de
    CONEXAO/autenticacao, nao de relacao ausente — um Supabase fora do ar ou
    uma credencial errada tambem levantam OperationalError, e confundir os
    dois faz a tela mentir "rode o schema" quando o problema e outro. O sinal
    correto vem do erro do driver: pgcode 42P01 (undefined_table) no
    Postgres, ou a mensagem "no such table" no SQLite (que nao tem pgcode).
    """
    orig = getattr(exc, "orig", None)
    pgcode = getattr(orig, "pgcode", None)
    if pgcode == _PGCODE_TABELA_AUSENTE:
        return True
    texto = str(exc).lower()
    if any(marca in texto for marca in _MARCAS_TABELA_AUSENTE):
        return True
    if "does not exist" in texto and "relation" in texto:
        return True
    return False


def mensagem_de_erro_ao_carregar(exc: Exception) -> str:
    """Traduz uma excecao ao carregar snapshots/alocacao para o texto a exibir.

    O schema 049 (tabelas de snapshot e de alocacao-alvo) pode ainda nao ter
    sido aplicado no Supabase: nesse caso a consulta cai numa tabela
    inexistente, o que e o primeiro-uso esperado, nao um erro de verdade — a
    pessoa usuaria ve a orientacao de backfill.

    Qualquer outra falha — incluindo conexao recusada ou autenticacao
    invalida, que tambem chegam como OperationalError — precisa continuar
    visivel para quem opera o app, mas NAO como texto cru de excecao Python
    na tela (driver, host, porta, link do SQLAlchemy): isso e detalhe de
    implementacao que nao ajuda a pessoa usuaria final e foi documentado como
    achado A-013. O chamador e responsavel por logar o `exc` original por
    inteiro via `logging.exception` antes de chamar esta funcao; aqui so
    decidimos qual mensagem amigavel mostrar.
    """
    if e_erro_de_tabela_ausente(exc):
        return MSG_SEM_SNAPSHOT
    return MSG_FALHA_AO_CARREGAR


def setores_sem_mapa(df: pd.DataFrame) -> list[tuple[str, str]]:
    """Pares (classe, setor bruto) que nao mapearam para um setor canonico.

    `nao_mapeados` espera o setor BRUTO, como a fonte escreveu (contrato da
    funcao, ver core/global_portfolio/taxonomy.py) — mas `df` (de
    montar_posicoes) carrega as duas versoes: `sector_raw` (texto original) e
    `sector` (ja canonico). Passar `sector` faria a funcao tentar re-traduzir
    um valor que ja é canonico (ex.: "consumer") e nao acharia correspondencia
    em nenhum vocabulario de origem — acusando quase todo ativo como "sem
    mapeamento". Por isso remontamos os registros com `sector_raw` no lugar
    de `sector` antes de chamar.

    Tambem filtra o fallback deliberado do modulo EUA (_US_SETOR_INDETERMINADO):
    ele já é, por definição, "sem setor na fonte" — listá-lo sob um aviso de
    "sem mapeamento canônico" sugeriria um problema no nosso mapa que não
    existe.
    """
    registros = (
        df[["asset_class", "sector_raw"]]
        .rename(columns={"sector_raw": "sector"})
        .to_dict(orient="records")
    )
    achados = nao_mapeados(registros)
    return [
        (classe, setor) for classe, setor in achados
        if not (classe == "us" and setor == _US_SETOR_INDETERMINADO)
    ]


def texto_setores_sem_mapa(sem_mapa: list[tuple[str, str]]) -> str:
    return ("Setores sem mapeamento canônico (contabilizados como Outros): "
            + ", ".join(f"{get_spec(c).label}/{s}" for c, s in sem_mapa))


def texto_classes_sem_posicao(sem_posicao: list[tuple[str, float]]) -> str:
    return ("Classes com alvo definido mas sem posições capturadas: "
            + ", ".join(f"{get_spec(c).label} ({a * 100:.0f}%)" for c, a in sem_posicao))


# ── formatação e rótulos ────────────────────────────────────────────────────

def fmt(valor: float | None, sufixo: str = "", casas: int = 2) -> str:
    if valor is None:
        return "—"
    return f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".") + sufixo


def fracao_para_percentual(fracao: float | None) -> float | None:
    """Converte uma fracao (contrato de MetricaAgregada.valor, ex.: dy_consolidado)
    para pontos percentuais de exibicao.

    core/global_portfolio/metrics.py::dy_consolidado devolve o DY como fracao
    (0,1307), nao como percentual (13,07) — o mesmo contrato que weight_global
    ja usa e que esta tela ja multiplica por 100 em varios outros cartoes
    (concentracao, top-N, peso por ativo). O card de DY historicamente
    esqueceu essa conversao e exibia "0,13%" em vez de "13,07%"; esta funcao
    torna a conversao explicita e testavel no ponto de formatacao, sem tocar
    o valor armazenado.
    """
    if fracao is None:
        return None
    return fracao * 100.0


def detalhe_cobertura(metrica) -> str:
    """Texto de rodape do card: cobertura e, se for o caso, o aviso."""
    pct = f"{metrica.cobertura * 100:.0f}%"
    if metrica.valor is None:
        return "sem dado disponível"
    if not metrica.confiavel:
        return f"⚠️ cobertura {pct} — abaixo do mínimo confiável"
    return f"cobertura {pct} · {metrica.n_ativos} ativos"


def cobertura_e_restricao(metrica) -> bool:
    """Sem dado ou abaixo do mínimo confiável é restrição; o resto, procedência."""
    return metrica.valor is None or not metrica.confiavel


def rotulo_maior(dimensao: str, chave: str | None) -> str:
    """Traduz a chave do maior item de uma dimensao de concentracao.

    Setor usa o mapa ROTULOS; classe de ativo usa o label do registry
    (`get_spec`) — a mesma fonte que qualquer outra tela usa para nomear
    b3/us/fii, em vez da chave crua. Pais e moeda ja chegam prontos para
    exibicao ('BR', 'USD') e nao passam por traducao nenhuma.

    Funcao pura para poder testar a decisao de rotulagem sem Streamlit,
    seguindo o padrao de estado_vazio/detalhe_cobertura.
    """
    if chave is None:
        return "—"
    if dimensao == "sector":
        return ROTULOS.get(chave, chave)
    if dimensao == "asset_class":
        try:
            return get_spec(chave).label
        except KeyError:
            return chave
    return chave


def delta_concentracao(dimensao: str, dados: dict) -> str:
    """Rodapé do cartão de concentração: o maior item e o peso dele."""
    maior = rotulo_maior(dimensao, dados["maior_nome"])
    return f'maior: {maior} · {fmt(dados["maior_peso"] * 100, "%", casas=1)}'


def top_ns_a_exibir(n_posicoes: int) -> list[int]:
    """Quais cartoes Top-N mostrar dado o numero de posicoes da carteira.

    `concentration.top_n(df, n)` satura no total (100%) quando `n` e maior ou
    igual ao numero de posicoes — mostrar dois cartoes saturados no mesmo
    valor so repete informacao (ex.: "Top 10" identico a "Top 5" numa
    carteira de 4 ativos). Por isso um tamanho so aparece quando e
    estritamente menor que o numero de posicoes. "Top 1" e sempre exibido,
    mesmo saturado, para a secao nunca ficar vazia (carteira de 1 ativo).
    """
    exibir = [n for n in _TOP_NS_CANDIDATOS if n < n_posicoes]
    if 1 not in exibir:
        exibir = [1] + exibir
    return exibir


def ajuda_top_n(n: int) -> str:
    return f"Participação somada das {n} maior(es) posição(ões) do patrimônio."


def texto_de_apoio_do_ativo(nome: str | None, classe_label: str, setor_label: str,
                            valor_brl: float | None) -> str:
    """Texto de apoio do card de um ativo: nome, classe, setor e, se houver, valor.

    valor_brl fica de fora quando None em vez de aparecer como travessão —
    ele so existe quando o usuario informou o patrimonio total no editor de
    alocacao; sem isso a ausencia e falta de entrada, nao um zero.
    """
    texto = f"{nome or '—'} · {classe_label} · {setor_label}"
    if valor_brl is not None:
        texto += f" · R$ {fmt(valor_brl, casas=0)}"
    return texto


def logo_url_ativo(asset_class: str | None, symbol: str) -> str:
    """URL pública do logo do ticker, por classe de origem.

    B3 e FII compartilham o mesmo CDN (ambos negociados na B3, mesma
    convenção de ticker já usada em `views/empresas_b3.py::_logo_url`); EUA
    usa o provedor de `core.market_companies.us_logo_url`, já usado em
    `views/empresas_americanas.py`. Quem desenha sempre cai no placeholder
    com a inicial quando a URL não responde — nunca quebra a página por logo
    ausente (achado A-012).
    """
    tk = (symbol or "").strip().upper()
    if asset_class == "us":
        return us_logo_url(tk)
    tk = tk.replace(".SA", "")
    return f"{_B3_LOGO_CDN}/{tk}.png"


def secoes_por_classe(df: pd.DataFrame) -> list[tuple[str, float, pd.DataFrame]]:
    """Quebra o quadro de posições em seções `(classe, peso agregado, sub)`.

    Classe é tipo e origem ao mesmo tempo no registry (ver
    `core.portfolio.registry.SPECS`), então agrupar por ela responde as duas
    perguntas de uma vez. Seções da maior participação para a menor, e DENTRO
    de cada uma o peso do ativo, decrescente — ordem alfabética intercalava
    ação brasileira, FII e empresa americana e dava o mesmo destaque a uma
    posição de 0,4% e a uma de 12%.

    O desempate é o `symbol`, não a ordem de chegada: dois ativos com o mesmo
    peso arredondado trocariam de lugar entre renderizações, e este projeto já
    perdeu tempo com ordenação parcial em carteira (ver a decisão de
    determinismo da seleção B3).

    Função pura, sem Streamlit: é ela que garante que a Composição e o Papel
    estratégico mostrem a MESMA carteira na MESMA ordem. Duas ordens para o
    mesmo patrimônio na mesma página é o que confunde de fato.
    """
    if df is None or df.empty:
        return []
    peso_por_classe = (
        df.groupby("asset_class")["weight_global"].sum().sort_values(ascending=False)
    )
    secoes: list[tuple[str, float, pd.DataFrame]] = []
    for classe in peso_por_classe.index:
        sub = (
            df[df["asset_class"] == classe]
            .sort_values(["weight_global", "symbol"], ascending=[False, True])
            .reset_index(drop=True)
        )
        secoes.append((classe, float(peso_por_classe[classe]), sub))
    return secoes


def titulo_de_classe(classe: str, peso: float, n: int) -> str:
    ativo_noun = "ativo" if n == 1 else "ativos"
    label = rotulo_maior("asset_class", classe)
    return f"{label} · {fmt(peso * 100, '%', casas=1)} do patrimônio · {n} {ativo_noun}"


def tabela_por_setor(df: pd.DataFrame) -> pd.DataFrame:
    """Aba "Por setor": Setor | Peso % | Ativos."""
    setores = concentration.por_dimensao(df, "sector")
    setores["sector"] = setores["sector"].map(lambda s: ROTULOS.get(s, s))
    setores["peso"] = (setores["peso"] * 100).round(2)
    setores.columns = ["Setor", "Peso %", "Ativos"]
    return setores


def tabela_por_pais(df: pd.DataFrame) -> pd.DataFrame:
    """Aba "Por país": País | Peso % | Ativos."""
    paises = concentration.por_dimensao(df, "country")
    paises["peso"] = (paises["peso"] * 100).round(2)
    paises.columns = ["País", "Peso %", "Ativos"]
    return paises


# ── a leitura da web (etapa 4h1) ───────────────────────────────────────────

def _texto_ou_none(valor) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, float) and math.isnan(valor):
        return None
    return str(valor)


def _numero(valor) -> float | None:
    try:
        x = float(valor)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _linhas_tabela(tabela: pd.DataFrame) -> list[dict]:
    return [
        {"rotulo": _texto_ou_none(linha[0]), "peso": _numero(linha[1]),
         "n_ativos": int(linha[2])}
        for linha in tabela.itertuples(index=False)
    ]


FATIA_SEM_POSICAO = "Sem posições"
_COR_SEM_POSICAO = "var(--cor-neutro)"


def fatias_da_pizza(linhas: list[dict], faltante: float = 0.0) -> list[dict]:
    """As linhas de uma dimensão como fatias: as maiores e o resto somado.

    Pizza com muitas fatias não se lê. Acima de ``MAX_FATIAS`` as menores viram
    uma só, com nome que diz quantas são; a tabela da Composição traz todas.

    ``faltante`` é o peso, em %, da parte da alocação sem posição capturada. Ela
    vira fatia própria: a pizza divide pela soma do que recebe e, sem ela, as
    classes que têm dado apareceriam maiores do que são.
    """
    ordenadas = sorted(
        ({"nome": linha["rotulo"] or "—", "valor": linha["peso"]} for linha in linhas
         if (linha["peso"] or 0) > 0),
        key=lambda f: (-f["valor"], f["nome"]))
    if len(ordenadas) > MAX_FATIAS:
        resto = ordenadas[MAX_FATIAS - 1:]
        ordenadas = [*ordenadas[:MAX_FATIAS - 1],
                     {"nome": f"Demais ({len(resto)})",
                      "valor": round(sum(f["valor"] for f in resto), 2)}]
    if round(faltante, 2) > 0:
        ordenadas.append({"nome": FATIA_SEM_POSICAO, "valor": round(faltante, 2),
                          "cor": _COR_SEM_POSICAO})
    return ordenadas


def _cobertura(rotulo: str, metrica, avisos: list[str], detalhes: list[str]) -> None:
    texto = f"{rotulo}: {detalhe_cobertura(metrica)}"
    alvo = avisos if cobertura_e_restricao(metrica) else detalhes
    if texto not in alvo:
        alvo.append(texto)


def montar_leitura(snapshots: dict, alvos: dict, *,
                   total_brl: float | None = None) -> dict:
    """A parte de leitura da tela, na ordem do Streamlit, sem gravar nada.

    Devolve ``{"info": texto}`` (e ``avisos``) quando não há o que consolidar
    — o mesmo ``st.info`` do Streamlit — ou as seções da etapa 4h1.
    """
    avisos: list[str] = []
    detalhes: list[str] = []

    vazio = estado_vazio(snapshots, alvos)
    if vazio == MSG_SEM_SNAPSHOT:
        return {"info": MSG_INDISPONIVEL, "avisos": [MSG_SEM_SNAPSHOT], "detalhes": []}
    if vazio:
        return {"info": vazio, "avisos": [], "detalhes": []}

    df = montar_posicoes(snapshots, alvos, total_brl=total_brl)
    if df.empty:
        return {"info": MSG_INDISPONIVEL, "avisos": [MSG_SEM_SNAPSHOT], "detalhes": []}

    sem_mapa = setores_sem_mapa(df)
    if sem_mapa:
        avisos.append(texto_setores_sem_mapa(sem_mapa))
    sem_posicao = classes_sem_posicao(snapshots, alvos)
    if sem_posicao:
        avisos.append(texto_classes_sem_posicao(sem_posicao))

    resumo = concentration.resumo(df)
    cartoes_conc = [
        {"id": ident, "titulo": titulo, "cor": cor,
         "valor": fmt(resumo[dim]["numero_efetivo"], casas=1),
         "detalhe": delta_concentracao(dim, resumo[dim]), "ajuda": AJUDA_EFETIVO}
        for ident, titulo, dim, cor in CARTOES_CONCENTRACAO
    ]
    cartoes_conc.append({
        "id": "gini", "titulo": "Desigualdade (Gini)", "cor": "#F472B6",
        "valor": fmt(concentration.gini(df["weight_global"]), casas=2),
        "detalhe": None, "ajuda": AJUDA_GINI,
    })

    top_n = [
        {"id": f"top{n}", "titulo": _ROTULOS_TOP[n], "cor": "#F97316",
         "valor": fmt(concentration.top_n(df, n) * 100, "%", casas=1),
         "ajuda": ajuda_top_n(n)}
        for n in top_ns_a_exibir(len(df))
    ]

    pl = metrics.valuation_agregado(df, "pe")
    pvp = metrics.valuation_agregado(df, "pvp")
    dy = metrics.dy_consolidado(df)
    cartoes_metricas = []
    for ident, rotulo, valor, metrica, cor in (
        ("pl", "P/L agregado", fmt(pl.valor), pl, "#5B8DEF"),
        ("pvp", "P/VP agregado", fmt(pvp.valor), pvp, "#38BDF8"),
        ("dy", "Dividend yield", fmt(fracao_para_percentual(dy.valor), "%"), dy, "#34D399"),
    ):
        _cobertura(rotulo, metrica, avisos, detalhes)
        cartoes_metricas.append({"id": ident, "titulo": rotulo, "valor": valor, "cor": cor})

    por_classe = metrics.qualidade_por_classe(df)
    itens_qualidade = []
    for classe in sorted(por_classe):
        metrica = por_classe[classe]
        label = get_spec(classe).label
        _cobertura(f"Qualidade {label}", metrica, avisos, detalhes)
        itens_qualidade.append({"id": classe, "titulo": label,
                                "valor": fmt(metrica.valor, casas=1), "cor": "#A78BFA"})

    classes = []
    pesos_classe = []
    for classe, peso, sub in secoes_por_classe(df):
        pesos_classe.append({"rotulo": rotulo_maior("asset_class", classe),
                             "peso": round(peso * 100, 2)})
        ativos = []
        for linha in sub.to_dict(orient="records"):
            symbol = linha.get("symbol", "—")
            asset_class = linha.get("asset_class")
            ativos.append({
                "symbol": symbol,
                "peso": fmt((linha.get("weight_global") or 0.0) * 100, "%", casas=2),
                "peso_num": _numero(linha.get("weight_global")),
                "apoio": texto_de_apoio_do_ativo(
                    linha.get("name"), rotulo_maior("asset_class", asset_class),
                    rotulo_maior("sector", linha.get("sector")),
                    _numero(linha.get("valor_brl")),
                ),
                "logo": logo_url_ativo(asset_class, symbol),
            })
        classes.append({"id": classe, "titulo": titulo_de_classe(classe, peso, len(sub)),
                        "ativos": ativos})

    setores = _linhas_tabela(tabela_por_setor(df))
    paises = _linhas_tabela(tabela_por_pais(df))
    # Os alvos somam 1 (``save_allocation_targets`` normaliza); o que falta nas
    # posições é classe alocada sem carteira capturada.
    faltante = (1.0 - float(df["weight_global"].sum())) * 100
    return {
        "info": None,
        "avisos": avisos,
        "detalhes": detalhes,
        "concentracao": cartoes_conc,
        "top_n": top_n,
        "metricas": {"cartoes": cartoes_metricas, "nota": NOTA_METRICAS},
        "qualidade": {"nota": NOTA_QUALIDADE, "itens": itens_qualidade,
                      "vazio": None if por_classe else SEM_SCORE},
        "composicao": {
            "classes": classes,
            "setores": setores,
            "paises": paises,
        },
        # Os títulos casam com os cartões "efetivos" por id: classes, setores, paises.
        "divisao": [
            {"id": "classes", "titulo": "Por classe", "fatias": fatias_da_pizza(pesos_classe, faltante)},
            {"id": "setores", "titulo": "Por setor", "fatias": fatias_da_pizza(setores, faltante)},
            {"id": "paises", "titulo": "Por país", "fatias": fatias_da_pizza(paises, faltante)},
        ],
    }


# ---------------------------------------------------------------------------
# Editor da alocação-alvo: os textos e as conversões do formulário.
# O Streamlit (``views/portfolio_global.py::_editor_de_alocacao``) e a web
# (``api/editor_alocacao.py``) usam estes mesmos; a gravação é a de
# ``core.portfolio.repository.save_allocation_targets``, que normaliza os
# pesos e recusa soma zero, peso negativo e classe desconhecida.
# ---------------------------------------------------------------------------

TITULO_EDITOR_ALOCACAO = "⚖️ Alocação-alvo por classe"
ROTULO_RENDA_FIXA = "Renda fixa (% do patrimônio)"
AJUDA_RENDA_FIXA = (
    "Fatia do patrimônio inteiro em renda fixa, Tesouro e fundos RF. "
    "Os pesos acima dividem o restante. Zero deixa a renda fixa fora "
    "do plano de aporte."
)
ROTULO_TOTAL = "Patrimônio total em R$ (opcional)"
AJUDA_TOTAL = "Se informado, a tabela mostra o valor por ativo. Não é usado nos percentuais."
BOTAO_SALVAR_ALOCACAO = "Salvar alocação"
MSG_ALOCACAO_SALVA = "Alocação-alvo salva."
BOTAO_DIVISAO_ESTUDO = "📚 Usar a divisão do estudo"
PESO_MAX_PCT = 100.0
RENDA_FIXA_MAX_PCT = 99.0


def valor_inicial_total(total_brl: float | None) -> float:
    """Valor inicial do campo de patrimônio total: o total salvo, ou 0.0.

    O bug original (total salvo sumindo a cada reabertura do formulário) veio
    de o campo nunca receber o total já persistido.
    """
    return float(total_brl) if total_brl is not None else 0.0


def renda_fixa_do_formulario(percentual: float | None) -> float | None:
    """% digitado -> fração salva. Zero (ou vazio) = renda fixa fora do plano.

    Zero não vira "alvo 0%": isso mandaria todo aporte para longe da renda
    fixa sem o usuário ter pedido.
    """
    if not percentual or float(percentual) <= 0:
        return None
    return float(percentual) / 100.0


def total_do_formulario(total: float | None) -> float | None:
    """Total digitado -> total salvo. Zero (ou vazio) = sem total de referência."""
    return float(total) if total else None


def divisao_do_estudo() -> dict:
    """A divisão do estudo nos campos do formulário, em %.

    Só preenche: quem salva é a pessoa, no botão de sempre. As três
    classes somam 90% e a gravação as normaliza sobre o que sobra da renda
    fixa, então 30/20/40 com 10% de renda fixa chega às partes do estudo."""
    pesos = {classe: referencia.DIVISAO[referencia.CLASSE_DO_MERCADO[classe]]
             for classe in asset_classes()}
    return {
        "botao": BOTAO_DIVISAO_ESTUDO,
        "texto": (
            "O estudo ficou com 30% em ações da B3, 20% em FIIs, 40% em fundos de índice "
            "do exterior e 10% em Selic. A divisão é aceitável, não provada, e serve para "
            f"quem investe por {referencia.PRAZO_MINIMO_ANOS} anos ou mais. O botão só "
            "preenche os campos; nada muda até você salvar. Depois de salvar, as três "
            "classes aparecem como 33%, 22% e 44%: são as mesmas partes, contadas sobre "
            "o que sobra depois da renda fixa."),
        "classes": pesos,
        "renda_fixa": referencia.DIVISAO["renda_fixa"],
    }


def campos_da_alocacao(alvos: dict, renda_fixa: float | None,
                       total_brl: float | None) -> dict:
    """Valores iniciais do formulário, em %, na ordem das classes registradas."""
    return {
        "classes": [
            {"id": classe, "rotulo": get_spec(classe).label,
             "valor": round(float(alvos.get(classe, 0.0)) * 100.0, 4)}
            for classe in asset_classes()
        ],
        "renda_fixa": round(float(renda_fixa or 0.0) * 100.0, 4),
        "total": valor_inicial_total(total_brl),
    }
