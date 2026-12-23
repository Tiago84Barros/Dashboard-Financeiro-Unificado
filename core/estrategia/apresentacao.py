"""
core/estrategia/apresentacao.py
O que a tela da estratégia mostra e encaminha, sem Streamlit.

Funções puras (ou que recebem as fontes como parâmetro) usadas pela tela do
Streamlit (``views/configuracoes_estrategia.py``) e pela API da web
(``api/configuracoes_estrategia.py``). Assim os dois caminhos montam o mesmo
contexto da entrevista, a mesma fala da IA e as mesmas diferenças do
formulário.
"""
from __future__ import annotations

from typing import Callable

from core.estrategia import politica as pol
from core.estrategia import repositorio as repo

ICONE_STATUS = {
    pol.NOT_STARTED: "⚪",
    pol.IN_PROGRESS: "🟡",
    pol.COMPLETED: "🟢",
    pol.NEEDS_REVIEW: "🟠",
}

RASCUNHO_MUDOU = ("Suas respostas mudaram em outra aba enquanto esta trabalhava, "
                  "e nada foi gravado aqui para não apagar o que foi salvo lá. "
                  "Recarregue a página e tente de novo.")
FALA_FIM = ("Tenho o que preciso para montar sua estratégia. Revise as respostas "
            "se quiser e clique em **Concluir estratégia**.")


def revisao(registro: repo.Registro) -> str | None:
    """Marca opaca do rascunho que a tela mostrou: muda a cada gravação.

    O formulário de revisão manda todos os campos que mostrou. Quem grava
    confere esta marca antes, para que um formulário aberto sobre um rascunho
    velho não apague o que outra aba (ou a entrevista) salvou depois.
    """
    quando = registro.updated_at
    return quando.isoformat() if quando is not None else None


def motivos_revisao(registro: repo.Registro) -> list[str]:
    """Por que a estratégia concluída caiu para revisão."""
    motivos = pol.erros_de_conclusao(registro.politica)
    if registro.schema_version != pol.SCHEMA_VERSION:
        motivos.append("O conjunto de perguntas mudou desde a conclusão.")
    if not motivos:
        motivos.append(f"Concluída há mais de {pol.REVISAO_DIAS} dias: "
                       "confirme se ainda vale.")
    return motivos


def linhas_respostas(politica: dict) -> list[dict]:
    """Uma linha por campo aplicável: Grupo, Campo, Resposta e Origem."""
    linhas = []
    for campo in pol.CAMPOS:
        if not pol.aplicavel(politica, campo.chave):
            continue
        ok = pol.preenchido(politica, campo.chave)
        item = politica.get(campo.chave) or {}
        linhas.append({
            "Grupo": campo.grupo,
            "Campo": campo.rotulo + (" *" if campo.obrigatorio else ""),
            "Resposta": (pol.formatar(campo.chave, item.get("value"))
                         if ok else "não informado"),
            "Origem": ({"entrevista": "Entrevista", "manual": "Formulário"}
                       .get(item.get("source"), "—") if ok else "—"),
        })
    return linhas


def diferencas(politica: dict, brutos: dict) -> tuple[dict, list[str]]:
    """(campos que mudaram, campos esvaziados). Pura.

    Só o que MUDOU é regravado. Salvar o formulário sem tocar num campo não
    troca a procedência dele de "entrevista" para "formulário", e um widget
    vazio nunca grava um valor que ninguém escolheu.
    """
    mudancas, remocoes = {}, []
    for chave, bruto in brutos.items():
        atual = pol.valor(politica, chave)
        if bruto is None:
            if atual is not None:
                remocoes.append(chave)
            continue
        normal, erro = pol.normalizar(chave, bruto)
        if erro or normal != atual:
            mudancas[chave] = bruto
    return mudancas, remocoes


def mensagem(papel: str, conteudo: str) -> dict:
    return {"role": papel, "content": conteudo,
            "at": repo._agora().isoformat()}


def fala_da_etapa(etapa) -> str:
    """O que a IA diz depois de ler a resposta (pergunta seguinte ou fim)."""
    fala = etapa.pergunta or FALA_FIM
    if etapa.proposta:
        fala += "\n\nSugestão de divisão: " + pol.formatar(
            "asset_class_targets", etapa.proposta) + ". Confirma?"
    return fala


def aviso_da_etapa(etapa) -> tuple[str, str] | None:
    """(tipo, texto) do recado depois da resposta, ou None."""
    if etapa.aviso:
        return "warning", etapa.aviso
    if etapa.aplicados:
        return "success", "Registrado: " + ", ".join(
            pol.POR_CHAVE[c].rotulo for c in etapa.aplicados) + "."
    return None


def montar_contexto(perfil_fn: Callable[[], str],
                    mercado_fn: Callable[[], str]) -> str:
    """O que o app já sabe, para a IA perguntar melhor. Nunca vira resposta.

    Carteira só em percentuais, nunca valores em reais. O perfil do Controle
    Financeiro vai em reais de propósito (pedido em 28/09/2026): a IA avalia
    renda, gasto, sobra e recorrências para sugerir aporte e reserva viáveis.
    Dado de demonstração (MOCK_MODE) fica de fora: pergunta guiada por dado
    inventado é pergunta errada.
    """
    partes = []
    try:
        perfil = perfil_fn()
        if perfil:
            partes.append("PERFIL FINANCEIRO do usuário (Controle Financeiro, "
                          "últimos 12 meses fechados):\n" + perfil)
    except Exception:  # noqa: BLE001
        pass
    try:
        from core.investimentos import get_carteira
        carteira = get_carteira()
        if carteira.get("data_source") == "real":
            if carteira.get("por_classe"):
                partes.append("Composição atual da carteira (% do valor de mercado): "
                              + "; ".join(f"{c['nome']} {c['pct_carteira']:.0f}%"
                                          for c in carteira["por_classe"]))
            from core.estrategia import encaixe_llm
            partes.append(encaixe_llm.texto_composicao(carteira))
    except Exception:  # noqa: BLE001
        pass
    try:
        from core.metas import get_metas
        metas = get_metas()
        if metas.get("data_source") == "real" and metas.get("metas"):
            partes.append("Metas financeiras cadastradas: " + "; ".join(
                f"{m['nome']} ({m['tipo_label']}, prazo {m['prazo_fmt']})"
                for m in metas["metas"]))
    except Exception:  # noqa: BLE001
        pass
    try:
        partes.append("\n" + mercado_fn())
    except Exception as exc:  # noqa: BLE001
        partes.append(f"CONTEXTO DE MERCADO: falha ao montar ({str(exc)[:160]}).")
    return "\n".join(partes)
