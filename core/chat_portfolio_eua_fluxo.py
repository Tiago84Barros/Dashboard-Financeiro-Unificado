"""Chat "Tire Dúvidas sobre o Portfólio" da Avaliação de Portfólio EUA.

Regra única do chat, sem Streamlit: a tela do Streamlit
(``views.analise_portfolio_us``) e a API da web (``api.chat_portfolio_eua``)
montam o mesmo contexto e pedem a mesma resposta por aqui.

O contexto tem a carteira salva (composição por setor e indústria, portão da
Inteligência dos Ativos na criação, empresas e, quando houver, a análise
qualitativa já executada), a camada ampla de ``core.llm_context_us``
(universo americano do armazém local e indústrias), a conjuntura de
``core.contexto_mercado`` e o veredito da Inteligência dos Ativos.
"""
from __future__ import annotations

from core import us_lista_estudo
from core.chat_memory import conversation_key
from core.inteligencia_ativos import veredito
from core.llm_b3 import chat_coerente
from core.llm_context_us import build_llm_context_for_us_portfolio_chat
from core.llm_grounding import aviso_ancoragem

TITULO = "💬 Tire Dúvidas sobre o Portfólio"
INTRO = ("Pergunte sobre múltiplos (P/L, EV/EBIT, retorno do FCL), medianas por "
         "indústria, comparações com empresas fora da carteira, concentração "
         "setorial, sensibilidade ao Fed ou a lógica da seleção. A IA consulta a "
         "carteira e o universo americano do warehouse local.")
PLACEHOLDER = "Pergunte sobre o portfólio…"
ESPERA = "Consultando carteira, universo americano e indústrias…"
CONTEXTO_FALHA = "chat da Avaliação de Portfólio EUA"


def tickers_da_carteira(model: dict) -> tuple[str, ...]:
    """Tickers da carteira salva, em ordem: a mesma tupla da memória."""
    return tuple(sorted(str(item.get("ticker") or "") for item in model.get("items", [])))


def chave_conversa(model: dict) -> str:
    """Chave da conversa salva. Streamlit e web leem o mesmo histórico."""
    return conversation_key("apus", ",".join(tickers_da_carteira(model)))


def pesos_do_modelo(model: dict) -> dict[str, float]:
    bruto = {
        str(it.get("ticker") or it.get("symbol") or "").upper(): float(it.get("weight") or 0)
        for it in model.get("items", [])
    }
    total = sum(bruto.values()) or 1.0
    return {k: v / total for k, v in bruto.items()}


def contexto_base(model: dict, state: dict, macro: dict,
                  pesos: dict[str, float]) -> str:
    """Contexto real da carteira americana para o chat."""
    items = model.get("items", [])
    por_peso = sorted(items, key=lambda it: -float(it.get("weight") or 0))
    linhas = ["PORTFÓLIO AMERICANO ATUALMENTE AVALIADO:"]
    linhas.append(f"  Nome: {model.get('name') or 'Carteira modelo EUA'}"
                  + (f" | Ano de compra: {model['ano_compra']}" if model.get("ano_compra") else ""))
    fundos = us_lista_estudo.e_do_estudo(model)
    linhas.append(f"  Nº de {'fundos de índice' if fundos else 'empresas'}: {len(items)}")
    if fundos:
        linhas.append(f"  {us_lista_estudo.AVISO_IA}")

    setores: dict[str, float] = {}
    industrias: dict[str, float] = {}
    for it in items:
        tk = str(it.get("ticker") or "").upper()
        peso = pesos.get(tk, 0.0)
        setores[str(it.get("setor") or "—")] = setores.get(str(it.get("setor") or "—"), 0.0) + peso
        rot = str(it.get("industria") or "—")
        industrias[rot] = industrias.get(rot, 0.0) + peso
    linhas.append("  Composição por setor: " + ", ".join(
        f"{s}={w*100:.0f}%" for s, w in sorted(setores.items(), key=lambda x: -x[1])))
    linhas.append("  Composição por indústria: " + ", ".join(
        f"{s}={w*100:.0f}%" for s, w in sorted(industrias.items(), key=lambda x: -x[1])[:10]))
    linhas.append("  Portão da Inteligência dos Ativos na criação (vetos e substituições):")
    linhas.extend(veredito.log_para_texto(veredito.log_do_payload(model.get("params_json"))))

    linhas.append(f"\n{'FUNDOS' if fundos else 'EMPRESAS'} DA CARTEIRA (dados gravados na Criação de Portfólio):")
    for it in por_peso:
        tk = str(it.get("ticker") or "").upper()
        meta = [f"peso={pesos.get(tk, 0.0)*100:.1f}%"]
        if it.get("industria"):
            meta.append(f"indústria={it['industria']}")
        if it.get("entry_score") is not None:
            meta.append(f"score_entrada={float(it['entry_score']):.1f}")
        if it.get("coverage") is not None:
            meta.append(f"cobertura={float(it['coverage']):.0f}%")
        linhas.append(f"  {tk} ({it.get('nome', '')}) | " + " | ".join(meta))

    if state:
        port_an = state.get("port_analise", {})
        items_an = state.get("items_analisados", [])
        pesos_novos = state.get("pesos_novos", {})
        linhas.append("\nANÁLISE QUALITATIVA (LLM) JÁ EXECUTADA:")
        linhas.append(
            f"  Qualidade: {port_an.get('qualidade_carteira','N/D')} | "
            f"Perspectiva 12m: {port_an.get('perspectiva_12m','N/D')} | "
            f"Score médio: {port_an.get('score_medio','N/D')}"
        )
        if port_an.get("resumo_executivo"):
            linhas.append(f"  Resumo: {port_an['resumo_executivo'][:400]}")
        for it in sorted(items_an, key=lambda x: -pesos_novos.get(x.get("ticker", ""), 0))[:30]:
            an = it.get("analise", {})
            extras = []
            if an.get("perspectiva"):
                extras.append(f"perspectiva={an['perspectiva']}")
            if an.get("resumo"):
                extras.append(f"tese={an['resumo'][:160]}")
            if extras:
                linhas.append(f"  {it.get('ticker', '')}: " + " | ".join(extras))
    else:
        linhas.append(
            "\nANÁLISE QUALITATIVA (LLM): ainda não executada nesta sessão. Os dados "
            "quantitativos acima já permitem responder a maioria das perguntas."
        )
    return "\n".join(linhas)


def contexto(model: dict, state: dict | None, macro: dict,
             pergunta: str) -> tuple[str, dict]:
    """Contexto completo de uma pergunta: (texto, avaliações do veredito)."""
    pesos = pesos_do_modelo(model)
    texto, meta = build_llm_context_for_us_portfolio_chat(
        user_question=pergunta,
        base_context=contexto_base(model, state or {}, macro, pesos),
        model=model,
        weights=pesos,
        macro=macro,
        portfolio_tickers=[str(it.get("ticker") or "") for it in model.get("items", [])],
    )
    from core.contexto_mercado import conjuntura_da_carteira

    texto = texto + "\n\n" + conjuntura_da_carteira("us", model.get("items", []))
    return veredito.anexar(texto, model.get("items", []),
                           (meta or {}).get("mentioned_tickers"), mercado="us")


def responder(context: str, history: list[dict], pergunta: str,
              avaliacoes: dict) -> tuple[str, str]:
    """(resposta conferida contra o veredito, aviso de ancoragem)."""
    resposta = chat_coerente(context, history, pergunta, avaliacoes)
    return resposta, aviso_ancoragem(resposta, context, pergunta)
