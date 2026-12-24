"""O que a tela "aporte e tempo" mostra, igual na web e no Streamlit.

``aporte_tempo`` faz a conta; aqui ela vira os dados e os textos da tela. Sem
Streamlit e sem FastAPI: quem chama lê a estratégia, a carteira e o resumo do
Controle Financeiro e entrega. Nada é gravado, a fonte que falhou é nomeada e a
resposta que a pessoa não deu nunca é suposta. Os textos não prometem ganho, não
mandam comprar nem vender e não mexem na divisão salva.
"""
from __future__ import annotations

from typing import Any

from core.estrategia import aporte_tempo as at
from core.estrategia import politica as pol
from core.estrategia.encaixe_fluxo import CHAVE_QUEDA, avisos_da_carteira
from core.estrategia.encaixe_queda import numero
from core.financeiro import patrimonio_investido_confiavel
from core.utils import fmt_moeda

CHAVE_FAZ = "makes_contributions"
CHAVE_APORTE = "monthly_contribution"
CHAVE_ANOS = "time_horizon_years"
CHAVE_PRAZO = "time_horizon"
VALOR_MAX = 1e12                # o mesmo limite dos campos em reais da web

#: Sempre visíveis na tela, com ou sem resposta.
AVISOS_FIXOS = (
    "Isto é uma conta com hipóteses, não é previsão. O rendimento pode ser menor, "
    "e até ficar abaixo da inflação.",
    "Os valores estão em dinheiro de hoje. A conta supõe que o aporte sobe todo ano "
    "junto com a inflação.",
    "O que você já tem investido conta inteiro como saído do seu bolso, mesmo a parte "
    "que já é ganho.",
    "Isto não é uma recomendação de compra ou venda.",
    "A reserva de emergência fica fora desta conta.",
)
#: De onde vêm os cenários. Mudou a medição de ``aporte_tempo``? Muda aqui.
ORIGEM = (
    "De onde vêm os cenários de 2%, 4% e 6%: de janeiro de 1999 a novembro de 2024, o CDI "
    "rendeu 5,9% ao ano acima da inflação e a bolsa brasileira (Ibovespa), 5,3%. Em períodos "
    "de 10 anos, o CDI ficou entre 1,9% e 9,8%, e a bolsa, entre -5,1% e 14,0%. Tudo antes de "
    "imposto e custo. A linha do imposto supõe 15% sobre o ganho, pago só no fim, e inflação "
    "de 4% ao ano. A alíquota real muda conforme o investimento e o prazo.")
#: A tela já tem o aviso do quadro da queda; este diz o que fazer aqui.
SEM_CARTEIRA = ("Não foi possível ler quanto você já tem investido. Escreva o valor para fazer a "
                "conta; a leitura da carteira falhou.")
SEM_SOBRA = ("Não há 12 meses do Controle Financeiro para comparar este aporte com o que "
             "sobra no seu mês. Falta lançamento ou a leitura falhou.")

_PERGUNTAS = {
    "inicial": "quanto você já tem investido",
    "aporte": "quanto consegue aportar por mês",
    "anos": "por quantos anos o dinheiro pode ficar investido",
}


def _resposta(politica: dict, chave: str) -> Any:
    """O valor respondido, se ainda passa na validação de hoje."""
    return pol.valor(politica, chave) if pol.preenchido(politica, chave) else None


def aporte_respondido(politica: dict) -> float | None:
    faz = _resposta(politica, CHAVE_FAZ)
    if faz is None:
        return None
    return _resposta(politica, CHAVE_APORTE) if faz else 0.0


def sobra_do_perfil(perfil: Any) -> dict | None:
    """Só o que a tela usa do resumo do Controle Financeiro."""
    if perfil is None:
        return None
    return {c: getattr(perfil, c) for c in
            ("sobra_media", "aporte_medio", "meses", "periodo", "meses_deficit")}


def inicio(politica: dict, carteira: dict | None) -> dict[str, Any]:
    """O que aparece antes de qualquer conta. Vazio é "não respondido"."""
    # A carteira de demonstração não é da pessoa; e zero pode ser só falta de cotação.
    real = carteira is not None and carteira.get("data_source") != "mock"
    prazo = _resposta(politica, CHAVE_PRAZO)
    return {
        "inicial": (patrimonio_investido_confiavel(carteira) or None) if real else None,
        "aporte": aporte_respondido(politica),
        "anos": _resposta(politica, CHAVE_ANOS),
        "prazo": dict(pol.POR_CHAVE[CHAVE_PRAZO].opcoes).get(prazo),
        "avisos": [SEM_CARTEIRA] if carteira is None else avisos_da_carteira(carteira),
        "avisos_fixos": list(AVISOS_FIXOS), "origem": ORIGEM,
    }


def _reais(v: float) -> str:
    return fmt_moeda(v, casas=0)


def texto_da_pergunta(falta: list[str]) -> str | None:
    if not falta:
        return None
    partes = [_PERGUNTAS[f] for f in falta]
    lista = partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " e " + partes[-1]
    return f"Para fazer a conta, falta dizer {lista}."


def texto_virada(ano: int | None) -> str:
    """Quando o rendimento passa do que foi colocado. None: não chega em 80 anos."""
    return "não chega" if ano is None else f"no ano {ano}"


def texto_anos(n: float) -> str:
    return f"{numero(n)} {'ano' if n == 1 else 'anos'}"


def _resumo(meio: at.Projecao, anos: float) -> str:
    texto = (f"Em {texto_anos(anos)}, rendendo {numero(meio.taxa_pct)}% ao ano acima da inflação, "
             f"você teria cerca de {_reais(meio.final)} em dinheiro de hoje.")
    if meio.final > 0:
        bolso = round(100 * meio.colocado / meio.final)
        texto += (f" De cada R$ 100, R$ {bolso} saem do seu bolso e R$ {100 - bolso} vêm do "
                  "rendimento.")
    return texto


def _cenario(p: at.Projecao, inicial: float, aporte: float) -> dict[str, Any]:
    virada = at.ano_da_virada(inicial, aporte, p.taxa_pct)
    return {**p.para_dict(), "virada": virada, "virada_texto": texto_virada(virada)}


def _queda(politica: dict, meio: at.Projecao) -> str:
    queda = _resposta(politica, CHAVE_QUEDA)
    fim = (" Render mais costuma exigir oscilar mais, sem certeza de que vai render. Veja o "
           "quadro “Quanto de bolsa combina com a queda que você aguenta?”.")
    if queda is None:
        return "Você ainda não disse qual queda aguenta na carteira." + fim
    return (f"Você disse que aguenta uma queda de {numero(queda)}%. Se ela vier bem no fim do "
            f"prazo, {_reais(meio.final)} viram {_reais(meio.final * (1 - queda / 100))}, e pode "
            "não haver tempo para recuperar." + fim)


def comparar_sobra(aporte: float, sobra: dict | None) -> dict[str, Any]:
    """O aporte planejado contra o que sobra no mês. Só avisa."""
    if sobra is None:
        return {"alerta": False, "texto": SEM_SOBRA}
    media, meses = sobra["sobra_media"], sobra["meses"]
    base = (f"em média por mês ({sobra['periodo']}, "
            f"{meses} {'mês' if meses == 1 else 'meses'} com lançamento)")
    aportado = f" Você aportou {_reais(sobra['aporte_medio'])} por mês nesse período."
    if media < 0:
        return {"alerta": aporte > 0,
                "texto": f"No Controle Financeiro, faltaram {_reais(-media)} {base}." + aportado}
    texto = f"No Controle Financeiro, sobraram {_reais(media)} {base}." + aportado
    if aporte > media:
        return {"alerta": True,
                "texto": texto + f" O aporte de {_reais(aporte)} está acima do que sobrou."}
    return {"alerta": False, "texto": texto}


def conta(politica: dict, inicial: float | None, aporte: float | None, anos: float | None,
          sobra: dict | None) -> dict[str, Any]:
    """A projeção e o peso de cada coisa. Sem resposta, pergunta."""
    falta = at.faltando(inicial, aporte, anos)
    vazio = {"falta": falta, "pergunta": texto_da_pergunta(falta), "resumo": None,
             "cenarios": [], "alavancas": [], "queda": None,
             "sobra": None if aporte is None else comparar_sobra(aporte, sobra)}
    if inicial is None or aporte is None or anos is None:
        return vazio
    linhas = at.cenarios(inicial, aporte, anos)
    meio = next(p for p in linhas if p.taxa_pct == at.TAXA_DO_MEIO)
    return {
        **vazio,
        "resumo": _resumo(meio, anos),
        "cenarios": [_cenario(p, inicial, aporte) for p in linhas],
        "alavancas": [a.para_dict() for a in at.alavancas(inicial, aporte, anos)],
        "queda": _queda(politica, meio),
    }


def fatos_para_salvar(politica: dict, aporte: float | None, anos: float | None) -> dict[str, Any]:
    """Só o que mudou, no formato da estratégia. O valor investido não é resposta dela."""
    fatos: dict[str, Any] = {}
    if aporte is not None and aporte != aporte_respondido(politica):
        fatos[CHAVE_FAZ] = aporte > 0
        if aporte > 0:
            fatos[CHAVE_APORTE] = aporte
    if anos is not None and anos != _resposta(politica, CHAVE_ANOS):
        fatos[CHAVE_ANOS] = anos
    return fatos
