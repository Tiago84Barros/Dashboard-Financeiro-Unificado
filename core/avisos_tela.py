"""O que é aviso para a pessoa e o que é dificuldade do app.

Pedido do dono de 29/12/2026: a tela não relata dificuldade do app (fonte fora
do ar, dado atrasado, papel sem cotação). Isso é tratado nos bastidores: o texto
sai da tela e vai para o log de lacunas, que o admin lê em Configurações >
Restrições.

As listas de avisos usam lista de PERMISSÃO: só fica o que fala da carteira, da
regra ou do que a pessoa pediu. Aviso novo nasce fora da tela até alguém
escrevê-lo aqui. O campo solto ``aviso`` tem o critério inverso, porque quase
sempre é explicação fixa: só sai quando o texto declara uma dificuldade.

Módulo puro: não registra nada e não conhece a web.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

#: Listas que a tela mostra como avisos.
CHAVES_LISTA = frozenset({"avisos", "outros_avisos", "lembretes", "avisos_dados",
                          "avisos_ancoragem", "cobertura", "lacunas_dados"})
#: Campos que só existem para contar uma dificuldade.
CHAVES_DIFICULDADE = frozenset({"aviso_memoria", "aviso_medida", "aviso_cotacao", "aviso_falha",
                                "aviso_beta", "aviso_nao_avaliados", "aviso_nao_calibrado",
                                "aviso_sem_cambio"})
#: Campo solto: explicação fixa na maioria das vezes.
CHAVE_SOLTA = "aviso"

#: ``(bloco, campo)`` que a tela deixou de mostrar, mas usa como estado: o valor
#: segue na resposta e o texto é registrado.
SO_REGISTRO = frozenset({("dossie", "erro"), ("cadeia", "erros")})

#: Valores de ``estado`` em que a ``mensagem`` ao lado conta uma dificuldade do
#: app, e não algo que a pessoa possa resolver. O estado segue na resposta.
ESTADOS_DIFICULDADE = frozenset({"cesta_indisponivel", "sem_pontos"})

#: Trechos dos avisos que CONTINUAM na tela.
CONTEUDO = (
    # Imposto e limites da empresa
    "RBT12 acima de",
    # O que o motor decidiu sobre a carteira
    "CARTEIRA DE EXCEÇÃO", "Limites de forma cedidos", "Nenhuma carteira foi montada nesta data",
    "Proteção por opacidade cedida além", "não fecha nos limites de concentração",
    "Proteção ajustada para preservar", "Fundos readmitidos com proteção cedida",
    "Nenhum FII passou pelos filtros estritos", "Nenhum segmento foi aprovado",
    "Cada fundo fica com", "Teto por ativo de", "para manter viabilidade", "inviável: mínimo matemático",
    "Tetos incompatíveis", "Teto de classe de",
    "Teto setorial de", "para a classe não pôde ser aplicado", "Projeção macro inviável",
    "reprovado(s) no piso de qualidade", "Nenhuma indústria aprovada",
    "A meta já passa do teto por ativo", "Restrição relaxada:", "ficou sem representante",
    "A carteira não perde o segmento", "O parecer qualitativo (LLM) ficou desligado",
    "O filtro nota + fatores está ligado", "fundos couberam", "O teto não foi afrouxado",
    "entrou MARCADO", "Restrições incompatíveis", "% (teto ",
    # Risco do papel
    "Diluição: a emissão de ações", "gira pouco (R$", "gira cerca de R$",
    "com volume medido abaixo de US$", "uma ação passa do dobro do alvo",
    # Resposta ao que a pessoa pediu
    "Sem carteira-alvo: nada a sugerir", "Informe um aporte maior que zero",
    "Fundos que você tem e que estão fora da carteira-alvo", "não está entre os FIIs da vitrine",
    "Nenhum gasto", "Sem gastos registrados em",
    "possíveis lançamentos em dobro", "possível lançamento em dobro",
    # Como ler o número
    "O passado não garante o futuro", "Isto é uma conta com hipóteses", "A conta usa índices de mercado",
    "CDB, LCI e LCA não mostram queda", "não é uma recomendação de compra ou venda",
    "A reserva de emergência e o dinheiro com data marcada",
    "atravessa o zero", "O veredito muda se", "Viés de sobrevivência",
    "Use como evidência direcional", "Avaliação por regras sobre os dados do app",
    "Confronto calculado em código", "Referência comparativa", "Relatório por regras",
    "Recomendação por regras", "Empresas do mesmo setor que você ainda não tem",
    "Nenhuma destas comparações é veredito", "Teórico: μ é o retorno ESPERADO",
)

#: Trechos que fazem do campo solto ``aviso`` uma dificuldade do app.
DIFICULDADE = (
    "indisponíve", "não pôde", "não puderam", "não respondeu", "não foi lid", "falhou",
    "não carreg", "Sem Selic observada", "sem cotação", "sem câmbio", "desatualizad",
    "Sem simulação", "não aplicada", "não convergiu",
)


def _normal(texto: str) -> str:
    return texto.replace("**", "").casefold()


_CONTEUDO = tuple(_normal(t) for t in CONTEUDO)
_DIFICULDADE = tuple(_normal(t) for t in DIFICULDADE)


def _texto(item: Any) -> str:
    if isinstance(item, Mapping):
        return str(item.get("texto") or item.get("mensagem") or "")
    return str(item or "")


def e_conteudo(texto: str) -> bool:
    """O aviso de uma lista fala com a pessoa, e não do app?"""
    normal = _normal(texto)
    return any(t in normal for t in _CONTEUDO)


def e_dificuldade(texto: str) -> bool:
    """O campo solto ``aviso`` conta uma dificuldade do app?"""
    normal = _normal(texto)
    return any(t in normal for t in _DIFICULDADE) and not e_conteudo(texto)


def separar(avisos: Iterable[Any]) -> tuple[list[Any], list[str]]:
    """``(o que fica na tela, os textos que vão para os bastidores)``."""
    tela: list[Any] = []
    bastidores: list[str] = []
    for item in avisos:
        texto = _texto(item)
        if e_conteudo(texto):
            tela.append(item)
        elif texto:
            bastidores.append(texto)
    return tela, bastidores


def limpar(conteudo: Any) -> tuple[Any, list[str]]:
    """Cópia da resposta sem as dificuldades do app, e os textos retirados."""
    fora: list[str] = []

    def andar(no: Any, bloco: Any = None) -> Any:
        if isinstance(no, list | tuple):
            return [andar(x, bloco) for x in no]
        if not isinstance(no, Mapping):
            return no
        saida: dict[Any, Any] = {}
        estado = no.get("estado")
        app_falhou = isinstance(estado, str) and estado in ESTADOS_DIFICULDADE
        for chave, valor in no.items():
            if app_falhou and chave == "mensagem" and _texto(valor):
                saida[chave] = None
                fora.append(_texto(valor))
                continue
            if (bloco, chave) in SO_REGISTRO:
                itens = valor if isinstance(valor, list | tuple) else [valor]
                fora.extend(t for t in map(_texto, itens) if t)
            if chave in CHAVES_LISTA and isinstance(valor, list | tuple):
                saida[chave], retirados = separar(valor)
                fora.extend(retirados)
            elif valor and isinstance(valor, str) and (
                    chave in CHAVES_DIFICULDADE or (chave == CHAVE_SOLTA and e_dificuldade(valor))):
                saida[chave] = None
                fora.append(valor)
            elif chave == CHAVE_SOLTA and isinstance(valor, Mapping) and e_dificuldade(_texto(valor)):
                # A legenda é neutra e diz o que a tela mostra no lugar: ela fica.
                saida[chave] = {**valor, "texto": None} if valor.get("legenda") else None
                fora.append(_texto(valor))
            else:
                saida[chave] = andar(valor, chave)
        return saida

    return andar(conteudo), fora
