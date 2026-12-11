"""
design/portfolio_global_cards.py — cards por ativo do Portfólio Global.

Substitui os `st.expander` de "Papel estratégico" e "Recomendações do motor de
movimentação". Um expander por ativo escondia o conteúdo atrás de um clique
cada: com 41 recomendações e 13 papéis, ler a tela custava 54 cliques, e o que
não se lê não influencia decisão nenhuma.

Só monta HTML. Nenhuma função aqui decide nada — papéis vêm de
`core.global_portfolio.roles`, recomendações de `...advisor`, e o custo de
`views.portfolio_global.texto_de_custo`. Refazer a conta aqui daria dois
números para o mesmo ativo, e a divergência não apareceria na tela.

Cada card sai em **uma** string e vai para um único `st.markdown`. Abrir a
`<div>` num bloco e fechar em outro já produziu moldura vazia neste projeto.
"""
from __future__ import annotations

from html import escape

from core.global_portfolio import advisor, roles
from core.portfolio_global_analise import card_papel
from design.componentes import cor_token

# Fundo, borda e texto saem como token, nao como literal. Enquanto eram
# ``#12151E``/``#E2E8F0`` cravados no atributo ``style``, o tema claro nao
# tinha por onde alcanca-los -- nenhuma regra de CSS vence um estilo inline
# sem ``!important``, e o token nem chegava ao elemento. O resultado era um
# bloco azul-escuro com texto claro no meio da pagina branca
# (`memoria: tema-claro-so-alcanca-o-que-passa-por-token`). O literal antigo
# fica como fallback: se o tema nao tiver definido a variavel, o card volta
# a ser exatamente o que era, em vez de herdar cor do navegador.
_FUNDO = "var(--app-surface, #12151E)"
_BORDA = "var(--app-border, #1E2533)"
_TEXTO = "var(--app-text, #E2E8F0)"
_TEXTO2 = "var(--app-text, #CBD5E0)"
_TEXTO3 = "var(--app-muted, #9CA3AF)"
_TEXTO4 = "var(--app-subtle, #718096)"

# As cores semanticas passam por ``cor_token`` pelo mesmo motivo, e com o
# mesmo mapa que o resto do app ja usa: no claro, ``#00C896`` sobre branco e
# ilegivel e vira ``--app-primary`` (#007e60).
POSITIVO = cor_token("#00C896")
NEGATIVO = cor_token("#FC5C7D")
INFO = cor_token("#4A9EFF")
ALERTA = cor_token("#F6C90E")
NEUTRO = cor_token("#9CA3AF")


def _t(texto: object) -> str:
    """Escapa e achata — linha em branco fecha o bloco HTML do Streamlit."""
    return escape(" ".join(str(texto).split()), quote=True)


def _moldura(accent: str, miolo: str) -> str:
    # ``background-color`` e nao o atalho ``background``: o atalho reescreve
    # ``background-image`` junto (`memoria: atalho-background-apaga-imagem-inline`).
    # ``accent`` chega literal de quem chama (``_ACCENT_ACAO`` na view) e passa
    # por ``cor_token`` aqui, para a borda acompanhar o tema sem obrigar cada
    # chamador a lembrar disso.
    return (
        f'<div style="background-color:{_FUNDO};border:1px solid {_BORDA};'
        f'border-left:3px solid {cor_token(accent)};border-radius:10px;'
        f'padding:12px 14px;height:100%;margin-bottom:10px;">{miolo}</div>'
    )


def _cabecalho(symbol: str, rotulo: str, cor: str,
               subtitulo: str = "") -> str:
    sub = (
        f'<div style="font-size:0.63rem;color:{_TEXTO4};'
        f'margin:-4px 0 8px 0;">{_t(subtitulo)}</div>' if subtitulo else ""
    )
    return (
        f'<div style="display:flex;justify-content:space-between;'
        f'align-items:baseline;gap:8px;margin-bottom:8px;">'
        f'<div style="font-size:1.0rem;font-weight:800;color:{_TEXTO};'
        f'letter-spacing:-0.01em;">{_t(symbol)}</div>'
        f'<div style="font-size:0.62rem;font-weight:800;text-transform:uppercase;'
        f'letter-spacing:0.08em;color:{cor_token(cor)};">{_t(rotulo)}</div></div>'
        f'{sub}'
    )


def _linha_papel(icone: str, titulo: str, detalhe: str, cor: str) -> str:
    detalhe_html = (
        f'<div style="font-size:0.68rem;color:{_TEXTO4};line-height:1.35;'
        f'margin-left:16px;">{_t(detalhe)}</div>' if detalhe else ""
    )
    return (
        f'<div style="margin-bottom:5px;">'
        f'<div style="font-size:0.74rem;color:{cor_token(cor)};font-weight:600;">'
        f'{icone} {_t(titulo)}</div>{detalhe_html}</div>'
    )


# Tom de cada linha do card (decidido em core.portfolio_global_analise.card_papel)
# para a cor do Streamlit. A web faz o mesmo mapa com as variaveis do tema.
_COR_DO_TOM = {"positivo": POSITIVO, "negativo": NEGATIVO, "alerta": ALERTA,
               "neutro": _TEXTO4}


def card_papel_html(entrada: roles.PapelDoAtivo, *,
                    classe_label: str | None = None,
                    peso: float | None = None) -> str:
    """Card de um `roles.PapelDoAtivo` — o mesmo conteúdo da tabela antiga.

    A tabela tinha uma linha por papel, sete no total, e para a maioria dos
    ativos cinco delas eram "— Não cumpre / —": régua de nada. Aqui cada papel
    cumprido ganha sua evidência numérica e os demais são agrupados em uma
    linha só. O que **não** muda é a distinção de três estados: "indeterminado"
    (sem dado para avaliar) nunca se mistura com "não cumpre" (regra avaliada e
    negada) — dizer "não cumpre" onde o certo é "não sabemos" afirmaria algo
    que o dado não sustenta.

    `classe_label` e `peso` são opcionais e só compõem a linha de procedência
    sob o ticker: origem e importância no patrimônio. Ausentes, o card é o que
    sempre foi — quem chama de fora do painel (teste, chat) não fica obrigado
    a inventar um peso.
    """
    card = card_papel(entrada, classe_label=classe_label, peso=peso)
    accent = INFO if card["cumpre"] else NEGATIVO
    partes = [_cabecalho(card["symbol"], card["rotulo"], accent, card["procedencia"])]
    for linha in card["linhas"]:
        partes.append(_linha_papel(linha["icone"], linha["titulo"], linha["detalhe"],
                                   _COR_DO_TOM[linha["tom"]]))
    if card["justificativa"]:
        partes.append(
            f'<div style="font-size:0.66rem;color:{_TEXTO4};line-height:1.35;'
            f'border-top:1px solid {_BORDA};margin-top:8px;padding-top:7px;">'
            f'{_t(card["justificativa"])}</div>'
        )
    return _moldura(accent, "".join(partes))


def card_recomendacao_html(acao: advisor.Acao, rotulo: str, accent: str,
                           custo: str) -> str:
    """Card de uma `advisor.Acao`.

    `rotulo`, `accent` e `custo` chegam prontos da view — em especial `custo`,
    que é `texto_de_custo` e existe para interceptar o `math.nan` da classe não
    calibrada ANTES de qualquer formatação numérica. Formatar o custo aqui
    imprimiria "nan" onde a regra manda dizer "não calibrado".
    """
    partes = [_cabecalho(acao.symbol, rotulo, accent)]
    partes.append(
        f'<div style="font-size:0.95rem;font-weight:800;color:{_TEXTO};'
        f'letter-spacing:-0.01em;">'
        f'{acao.peso_atual * 100:.2f}% → {acao.peso_sugerido * 100:.2f}%</div>'
        f'<div style="font-size:0.66rem;color:{_TEXTO4};line-height:1.35;'
        f'margin-bottom:7px;">{_t(custo)}</div>'
    )
    if acao.score is not None:
        partes.append(
            f'<div style="font-size:0.68rem;color:{_TEXTO3};">'
            f'score {acao.score:+.3f}</div>'
        )
    if acao.componentes:
        # Os sinais em linha, ordenados por nome: o dataframe antigo custava um
        # clique e uma tabela inteira para mostrar quatro pares nome/valor.
        sinais = " · ".join(
            f'{_t(nome)} <span style="color:{_TEXTO2};font-weight:700;">'
            f'{valor:+.3f}</span>'
            for nome, valor in sorted(acao.componentes.items())
        )
        partes.append(
            f'<div style="font-size:0.66rem;color:{_TEXTO4};line-height:1.5;'
            f'margin-top:4px;">{sinais}</div>'
        )
    # Quais analisadores produziram sinal é procedência técnica: a view
    # registra no log de lacunas (detalhe_tecnico), o card não a exibe.
    if acao.macro_delta is not None:
        cor = POSITIVO if acao.macro_delta >= 0 else NEGATIVO
        partes.append(
            f'<div style="font-size:0.66rem;color:{cor};margin-top:5px;">'
            f'macro desde a criação: {acao.macro_delta:+.2f}/100</div>'
        )
    if not acao.custo_calibrado:
        partes.append(
            f'<div style="font-size:0.63rem;color:{ALERTA};margin-top:6px;'
            f'border-top:1px solid {_BORDA};padding-top:6px;">'
            f'⚠️ custo não calibrado — mantida em vez de executada</div>'
        )
    return _moldura(accent, "".join(partes))
