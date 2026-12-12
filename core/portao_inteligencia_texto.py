"""Textos do portão da Inteligência dos Ativos nas telas de criação de
carteira (Empresas B3, Empresas Americanas, Seleção de FIIs).

Regra única para ``design.portao_inteligencia`` (Streamlit) e para a API web.
O log vem de ``veredito.filtrar_selecao`` ou ``veredito.reotimizar_sem_vetados``.
"""
from __future__ import annotations

TITULO = "🧭 Inteligência dos Ativos — vetos e substituições"
TITULO_SALVO = "🧭 Inteligência dos Ativos na criação desta carteira"

# Quem entra no lugar do vetado e o grupo da vaga, por tela. A criação e a
# leitura da carteira salva usam o mesmo texto.
COMO_SUBSTITUI = {
    "b3": "O substituto é o próximo do ranking do MESMO segmento e herda o peso.",
    "us": ("O substituto é o próximo do ranking da MESMA indústria que também "
           "passa no piso de qualidade; os pesos são reotimizados."),
    "fii": ("O otimizador remonta a carteira sem o vetado, sob as mesmas "
            "restrições; quem entra é escolha dele, não herança de vaga."),
}
GRUPO = {"b3": "segmento", "us": "indústria", "fii": "tipo"}

# Carteira salva: ``None`` é carteira salva antes do registro (não se sabe);
# log sem nada é "nada vetado".
SALVO_SEM_LOG = (
    "Esta carteira foi salva antes de o log do portão ser gravado: "
    "não dá para saber o que foi vetado ou substituído na criação. "
    "Refaça e salve a seleção para registrá-lo.")
SALVO_SEM_CONTEUDO = (
    "Na criação, nenhum nome foi vetado nem substituído e todas as "
    "avaliações estavam disponíveis.")


def tem_conteudo(log: dict | None) -> bool:
    return bool(log) and any(log.values())


def aberto(log: dict | None) -> bool:
    """O bloco nasce aberto quando há veto ou veto persistente."""
    return bool(log and (log.get("vetados") or log.get("persistentes")))


def legenda(como_substitui: str) -> str:
    return ("A carteira criada é compra: nome que a Inteligência dos Ativos "
            "manda avaliar troca ou não aportar (alerta eliminatório, qualidade "
            f"frágil) não entra. {como_substitui} Nada aqui altera score; "
            "avaliação indisponível não veta, mas é listada.")


def linha_vetado(v: dict) -> str:
    return f"❌ **{v['tk']}** ({v['segmento']}) — {v['limite']}: {v['motivo']}"


def linha_substituicao(s: dict) -> str:
    return f"🔁 **{s['entra']}** entra no lugar de **{s['sai']}** ({s['segmento']})"


def linha_vaga_vazia(s: dict, grupo: str) -> str:
    return (f"⬜ Vaga de **{s['sai']}** ({s['segmento']}) ficou "
            f"vazia: nenhum substituto do mesmo {grupo} passou.")


def linha_indisponivel(s: dict) -> str:
    return (f"⚠️ **{s['tk']}** ({s['segmento']}): avaliação "
            "indisponível; entrou sem o portão.")


def linha_persistente(v: dict) -> str:
    return (f"**{v['tk']}** ({v['segmento']}) continua na carteira com "
            f"limite {v['limite']}: o otimizador não fechou a carteira "
            "sem ele. Não aporte nele sem rever o alerta.")


def linhas(log: dict | None, grupo: str = "segmento") -> list[dict]:
    """Todas as linhas do bloco, na ordem da tela.

    Cada item tem ``tipo`` (vetado, substituicao, vaga_vazia, indisponivel,
    persistente), ``texto`` (markdown curto) e, quando há, ``detalhe`` -- o
    texto técnico que o Streamlit manda para a aba Restrições.
    """
    log = log or {}
    saida: list[dict] = []
    saida += [{"tipo": "vetado", "texto": linha_vetado(v)}
              for v in log.get("vetados", ())]
    saida += [{"tipo": "substituicao", "texto": linha_substituicao(s)}
              for s in log.get("substituicoes", ())]
    saida += [{"tipo": "vaga_vazia", "texto": linha_vaga_vazia(s, grupo)}
              for s in log.get("vagas_vazias", ())]
    saida += [{"tipo": "indisponivel", "texto": linha_indisponivel(s),
               "detalhe": f"Avaliação indisponível: {s['erro']}"}
              for s in log.get("indisponiveis", ())]
    saida += [{"tipo": "persistente", "texto": linha_persistente(v),
               "detalhe": f"Veto persistente: {v['motivo']}"}
              for v in log.get("persistentes", ())]
    return saida


def salvo(log: dict | None, tela: str) -> dict:
    """O bloco do portão da carteira salva para a API web: título, se nasce
    aberto, a nota (sem log ou sem conteúdo) ou legenda e linhas."""
    if log is None or not tem_conteudo(log):
        return {"titulo": TITULO_SALVO, "aberto": aberto(log),
                "nota": SALVO_SEM_LOG if log is None else SALVO_SEM_CONTEUDO,
                "legenda": None, "linhas": []}
    return {"titulo": TITULO_SALVO, "aberto": aberto(log), "nota": None,
            "legenda": legenda(COMO_SUBSTITUI[tela]),
            "linhas": linhas(log, GRUPO[tela])}
