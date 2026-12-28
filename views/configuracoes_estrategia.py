"""
views/configuracoes_estrategia.py
🎯 Estratégia de Investimentos, mostrada em Investimentos → Inteligência dos
Ativos (abaixo do onboarding quando a aba está bloqueada; em "Minha
estratégia", no fim da página, quando liberada). Até 27/09/2026 morava em
Configurações → Geral.

O corpo do bloco: estado, progresso, entrevista guiada, formulário de revisão
e as ações do ciclo de vida (iniciar, continuar, concluir, editar, descartar).
A moldura fica em ``views/inteligencia_ativos.py``. Renderize uma vez só por
página: as chaves dos widgets são fixas.

Regras e SQL moram em ``core/estrategia``; a entrevista, em
``core/llm_estrategia``. Aqui só se lê, mostra e encaminha.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core import llm_estrategia as entrevista
from core.estrategia import apresentacao as apr
from core.estrategia import encaixe_fluxo, perfil_financeiro
from core.estrategia import politica as pol
from core.estrategia import repositorio as repo
from core.user_context import user_cache_data
from core.utils import escapar_cifrao
from design.aviso_ia import render_aviso_ia_gratuita
from design.lacunas import aviso_lacuna, detalhe_tecnico, falha_de_acao
from views import estrategia_aporte, estrategia_encaixe, estrategia_referencia

_MODO = "cfg_estrategia_modo"
_FLASH = "cfg_estrategia_flash"
_CONFIRMA_DESCARTE = "cfg_estrategia_confirma_descarte"
_MODO_CHAT = "💬 Entrevista"
_MODO_FORM = "📝 Revisar respostas"

_ICONE_STATUS = apr.ICONE_STATUS
_NAO_INFORMADO = "— não informado —"


def render() -> None:
    _mostrar_flash()
    try:
        estado = repo.carregar()
    except Exception as exc:  # noqa: BLE001
        falha_de_acao("Não foi possível ler a estratégia.", exc)
        return
    if estado.tabela_ausente:
        st.info("A configuração da estratégia não está disponível no momento.")
        aviso_lacuna(
            "A tabela da estratégia ainda não existe neste banco. Rode a "
            f"migration 076 (`{repo.MIGRATION}`) no Supabase.",
            codigo="tela.estrategia.tabela_ausente")
        return

    _render_situacao(estado)

    if estado.rascunho is not None:
        _render_rascunho(estado)
    elif estado.vigente is not None:
        _render_vigente(estado.vigente)
    else:
        st.caption("Uma entrevista curta, uma pergunta por vez. Dá para parar "
                   "e continuar depois; nada vale para a análise até você "
                   "concluir.")
        if st.button("▶️ Iniciar configuração", key="cfg_estrategia_iniciar",
                     type="primary"):
            iniciar()

    atual = estado.rascunho or estado.vigente
    if atual is not None:
        estrategia_referencia.render(
            atual.politica,
            salvar=(None if estado.rascunho is None
                    else lambda fatos: _salvar_respostas(estado.rascunho, fatos)))
        estrategia_encaixe.render(
            atual.politica,
            salvar=(None if estado.rascunho is None
                    else lambda queda: _salvar_queda(estado.rascunho, queda)))
        estrategia_aporte.render(
            atual.politica,
            salvar=(None if estado.rascunho is None
                    else lambda fatos: _salvar_respostas(estado.rascunho, fatos)))
        with st.expander("Como a IA vai ler sua estratégia"):
            if estado.rascunho is not None:
                st.caption("Isto é o rascunho. A análise lê a versão concluída.")
            st.code(pol.texto_da_politica(atual.politica, versao=atual.version,
                                          status=atual.status), language=None)


# -- situação ------------------------------------------------------------------

def texto_situacao(estado: repo.Estado) -> tuple[str, float, str]:
    """(linha de status, fração do progresso, rótulo do progresso). Pura."""
    status = estado.status
    linha = f"{_ICONE_STATUS.get(status, '')} **{pol.ROTULO_STATUS[status]}**"
    if estado.vigente is not None:
        v = estado.vigente
        linha += f" · versão {v.version}"
        if v.completed_at:
            linha += f" · concluída em {v.completed_at:%d/%m/%Y}"
    if estado.rascunho is not None and estado.vigente is not None:
        linha += (f" · editando a versão {estado.rascunho.version} "
                  "(a atual continua valendo até você concluir)")
    base = estado.rascunho or estado.vigente
    pct = base.progresso.pct if base is not None else 0.0
    return linha, pct / 100, f"Configuração da estratégia: {pct:.0f}% concluída"


def _render_situacao(estado: repo.Estado) -> None:
    linha, fracao, rotulo = texto_situacao(estado)
    st.markdown(linha)
    st.progress(fracao, text=rotulo)
    base = estado.rascunho or estado.vigente
    if base is not None:
        prog = base.progresso
        st.caption(
            f"Campos mínimos: {prog.obrigatorios_ok} de "
            f"{prog.obrigatorios_total} · complementares: "
            f"{prog.complementares_ok} de {prog.complementares_total}")


def _motivos_revisao(registro: repo.Registro) -> list[str]:
    return apr.motivos_revisao(registro)


# -- política vigente, sem edição aberta ---------------------------------------

def _render_vigente(vigente: repo.Registro) -> None:
    if vigente.status == pol.NEEDS_REVIEW:
        st.warning("Esta estratégia precisa de revisão antes de voltar a "
                   "servir de premissa:\n\n"
                   + "\n".join(f"- {m}" for m in _motivos_revisao(vigente)))
    _render_alertas(vigente.politica)
    st.dataframe(tabela_respostas(vigente.politica), hide_index=True,
                 width="stretch")
    if st.button("✏️ Editar estratégia", key="cfg_estrategia_editar",
                 type="primary"):
        iniciar()


def tabela_respostas(politica: dict) -> pd.DataFrame:
    return pd.DataFrame(apr.linhas_respostas(politica))


def _render_alertas(politica: dict) -> None:
    avisos = pol.alertas(politica)
    if avisos:
        st.info("Pontos de atenção (não impedem concluir):\n\n"
                + "\n".join(f"- {a}" for a in avisos))


# -- rascunho -----------------------------------------------------------------

def _render_rascunho(estado: repo.Estado) -> None:
    rascunho = estado.rascunho
    modo = st.radio("Como continuar", [_MODO_CHAT, _MODO_FORM], key=_MODO,
                    horizontal=True, label_visibility="collapsed")
    if modo == _MODO_CHAT:
        _render_entrevista(rascunho)
    else:
        _render_formulario(rascunho)

    _render_alertas(rascunho.politica)
    prog = rascunho.progresso
    if not prog.minimos_completos:
        st.caption("Para concluir falta: " + ", ".join(
            pol.POR_CHAVE[c].rotulo for c in prog.faltantes) + ".")

    col_ok, col_descarte = st.columns([1, 1])
    with col_ok:
        if st.button("✅ Concluir estratégia", key="cfg_estrategia_concluir",
                     type="primary", disabled=not prog.minimos_completos,
                     width="stretch"):
            ok, erros = repo.concluir(rascunho.id)
            if ok:
                _flash("success", f"Estratégia concluída (versão "
                                  f"{rascunho.version}). A análise "
                                  "inteligente dos seus ativos já está "
                                  "disponível nesta aba.")
                st.rerun()
            st.error("Não foi possível concluir:\n\n"
                     + "\n".join(f"- {e}" for e in erros))
    with col_descarte:
        rotulo = ("Descartar esta edição" if estado.vigente
                  else "Descartar rascunho")
        confirmado = st.checkbox(f"{rotulo} (não há como desfazer)",
                                 key=_CONFIRMA_DESCARTE)
        if st.button(f"🗑️ {rotulo}", key="cfg_estrategia_descartar",
                     disabled=not confirmado, width="stretch"):
            repo.descartar_rascunho(rascunho.id)
            st.session_state.pop(_CONFIRMA_DESCARTE, None)
            _flash("info", "Rascunho descartado."
                   + (" A versão concluída continua valendo."
                      if estado.vigente else ""))
            st.rerun()


# -- entrevista ----------------------------------------------------------------

def _render_entrevista(rascunho: repo.Registro) -> None:
    disponivel = entrevista.llm_disponivel()
    if disponivel:
        st.caption("A IA registra só o que você disser; nada é suposto.")
        render_aviso_ia_gratuita()
        detalhe_tecnico(
            "Provedores de IA da entrevista: "
            + ", ".join(entrevista.provedores_disponiveis()),
            codigo="estrategia.provedores_ia")
    else:
        st.info("A entrevista com a IA não está disponível no momento. Você "
                f"ainda pode preencher tudo em **{_MODO_FORM}**.")
        aviso_lacuna("Nenhum provedor de IA configurado para a entrevista "
                     "da estratégia.",
                     codigo="tela.estrategia.sem_provedor_ia")

    perfil = _perfil_financeiro()
    with st.expander("📊 O que a IA vê das suas finanças"):
        if perfil:
            st.caption("Resumo do Controle Financeiro que a IA lê para avaliar "
                       "seu padrão de gasto e sugerir uma estratégia viável. "
                       "É contexto, não resposta: só entra na estratégia o que "
                       "você confirmar.")
            st.markdown(escapar_cifrao(perfil))
        else:
            st.caption("Sem lançamentos reais no Controle Financeiro dos últimos "
                       "12 meses. A IA vai perguntar sobre renda e gastos em "
                       "vez de avaliá-los.")

    # A conversa mora num container aberto antes do st.chat_input. Dentro de
    # aba ou coluna a barra aparece onde é chamada; a pergunta nova e a
    # resposta escritas aqui ficam acima dela, e a barra fica no fim do chat.
    conversa = st.container()
    historico = list(rascunho.entrevista)
    if not historico:
        historico = [_msg("assistant", entrevista.abertura(rascunho.politica))]
    for m in historico:
        with conversa.chat_message(m["role"]):
            st.markdown(escapar_cifrao(m["content"]))

    turnos = sum(1 for m in historico if m["role"] == "user")
    if turnos >= entrevista.MAX_TURNOS:
        st.caption(f"A entrevista chegou ao limite de {entrevista.MAX_TURNOS} "
                   f"respostas. Ajuste o que faltar em **{_MODO_FORM}**.")
        return
    if not disponivel:
        return

    resposta = st.chat_input("Sua resposta", key="cfg_estrategia_resposta")
    if not resposta:
        return
    with conversa.chat_message("user"):
        st.markdown(escapar_cifrao(resposta))
    with conversa, st.spinner("Lendo sua resposta..."):
        etapa = entrevista.proxima_etapa(
            rascunho.politica, historico, resposta, contexto=_contexto())
    fala = apr.fala_da_etapa(etapa)
    historico += [_msg("user", resposta), _msg("assistant", fala)]
    try:
        repo.salvar_rascunho(rascunho.id, etapa.politica, historico,
                             esperado_em=rascunho.updated_at)
    except repo.RascunhoMudou:
        with conversa:
            st.warning(apr.RASCUNHO_MUDOU)
        return
    except Exception as exc:  # noqa: BLE001
        with conversa:
            falha_de_acao("A resposta não foi gravada.", exc)
        return
    recado = apr.aviso_da_etapa(etapa)
    if recado:
        _flash(*recado)
    st.rerun()


def _msg(papel: str, conteudo: str) -> dict:
    return apr.mensagem(papel, conteudo)


@user_cache_data(ttl=600)
def _perfil_financeiro() -> str:
    """Resumo de 12 meses do Controle Financeiro ("" sem dado real).

    Cacheado por dono: a entrevista reexecuta a cada resposta, e o resumo lê
    12 meses de lançamentos mais o cartão.
    """
    perfil = perfil_financeiro.carregar()
    return perfil_financeiro.texto(perfil) if perfil else ""


@st.cache_data(ttl=600, show_spinner=False)
def _contexto_mercado() -> str:
    """Macro, curva, câmbio e noticiário geral (regra 10 da entrevista).

    Cacheado: a entrevista reexecuta a cada resposta e o bloco lido do armazém
    local levou 25 s frio (30/09/2026). Não é dado do usuário, então o cache é
    comum a todos.
    """
    from core.contexto_mercado import bloco_contexto_mercado
    return bloco_contexto_mercado()


def _contexto() -> str:
    """O que o app já sabe, para a IA perguntar melhor (``apr.montar_contexto``).

    As fontes são lidas aqui, na hora da chamada: os testes trocam
    ``_perfil_financeiro`` e ``_contexto_mercado`` deste módulo.
    """
    return apr.montar_contexto(_perfil_financeiro, _contexto_mercado)


# -- formulário de revisão -----------------------------------------------------

def _chave_widget(rid: str, campo: str) -> str:
    return f"cfg_estrategia_{rid}_{campo}"


def _chave_revisao(rid: str) -> str:
    return f"cfg_estrategia_revisao_{rid}"


_TIPOS_POR_CLASSE = ("alocacao", "limites")


def _chaves_widgets(rid: str) -> list[str]:
    """Chaves de sessão de todos os widgets do formulário, uma por número."""
    chaves = []
    for campo in pol.CAMPOS:
        chave = _chave_widget(rid, campo.chave)
        if campo.tipo in _TIPOS_POR_CLASSE:
            chaves += [f"{chave}_{classe}" for classe, _ in pol.CLASSES]
        else:
            chaves.append(chave)
    return chaves


def _esquecer_formulario(rid: str) -> None:
    """Os widgets voltam a nascer do rascunho gravado, e a revisão com eles."""
    for chave in _chaves_widgets(rid):
        st.session_state.pop(chave, None)
    st.session_state.pop(_chave_revisao(rid), None)


def _render_formulario(rascunho: repo.Registro) -> None:
    politica = rascunho.politica
    brutos: dict[str, object] = {}
    # Os widgets guardam o que mostraram desde que nasceram; a revisão
    # anotada aqui é a do rascunho de que nasceram. Outra aba (ou a entrevista)
    # que grave depois muda a revisão, e o envio deste formulário apagaria o
    # que foi salvo lá com os valores velhos que ele ainda mostra.
    chave_rev = _chave_revisao(rascunho.id)
    if any(c not in st.session_state for c in _chaves_widgets(rascunho.id)):
        st.session_state[chave_rev] = apr.revisao(rascunho)
    with st.form(key=f"cfg_estrategia_form_{rascunho.id}", border=False):
        grupo = None
        for campo in pol.CAMPOS:
            if campo.grupo != grupo:
                grupo = campo.grupo
                st.markdown(f"**{grupo}**")
            brutos[campo.chave] = _widget(campo, politica, rascunho.id)
        enviado = st.form_submit_button("💾 Salvar respostas", type="primary")
    if not enviado:
        return
    if st.session_state.get(chave_rev) != apr.revisao(rascunho):
        _esquecer_formulario(rascunho.id)
        _flash("warning", apr.RASCUNHO_MUDOU)
        st.rerun()

    mudancas, remocoes = diferencas(politica, brutos)
    nova, erros = pol.aplicar(politica, mudancas, fonte="manual")
    for chave in remocoes:
        nova = pol.remover(nova, chave)
    if erros:
        st.error("Não foi salvo:\n\n" + "\n".join(f"- {e}" for e in erros.values()))
        return
    if not mudancas and not remocoes:
        st.info("Nenhuma resposta mudou.")
        return
    _gravar_rascunho(rascunho, nova, f"{len(mudancas) + len(remocoes)} "
                                     "resposta(s) atualizada(s).")


def _gravar_rascunho(rascunho: repo.Registro, nova: dict, recado: str) -> None:
    """Grava, faz os campos nascerem do que foi gravado e reexecuta a tela."""
    try:
        repo.salvar_rascunho(rascunho.id, nova, rascunho.entrevista,
                             esperado_em=rascunho.updated_at)
    except repo.RascunhoMudou:
        _esquecer_formulario(rascunho.id)
        _flash("warning", apr.RASCUNHO_MUDOU)
        st.rerun()
    except Exception as exc:  # noqa: BLE001
        falha_de_acao("Não foi possível salvar.", exc)
        return
    _esquecer_formulario(rascunho.id)
    _flash("success", recado)
    st.rerun()


def _salvar_queda(rascunho: repo.Registro, queda: float) -> None:
    """A queda respondida no painel vira resposta do rascunho, e só ela."""
    _salvar_respostas(rascunho, {encaixe_fluxo.CHAVE_QUEDA: queda})


def _salvar_respostas(rascunho: repo.Registro, fatos: dict) -> None:
    """Só as respostas que o painel entregou; o resto do rascunho fica como está."""
    nova, erros = pol.aplicar(rascunho.politica, fatos, fonte="manual")
    if erros:
        st.error("Não foi salvo:\n\n" + "\n".join(f"- {e}" for e in erros.values()))
        return
    _gravar_rascunho(rascunho, nova, "Resposta salva na estratégia.")


def diferencas(politica: dict, brutos: dict) -> tuple[dict, list[str]]:
    """(campos que mudaram, campos esvaziados). Ver ``apr.diferencas``."""
    return apr.diferencas(politica, brutos)


def _widget(campo: pol.Campo, politica: dict, rid: str):
    atual = pol.valor(politica, campo.chave)
    chave = _chave_widget(rid, campo.chave)
    rotulo = campo.rotulo + (" *" if campo.obrigatorio else "")

    if campo.tipo == "escolha":
        opcoes = [None] + [k for k, _ in campo.opcoes]
        rotulos = dict(campo.opcoes)
        return st.selectbox(
            rotulo, opcoes, key=chave,
            index=opcoes.index(atual) if atual in opcoes else 0,
            format_func=lambda k: _NAO_INFORMADO if k is None else rotulos[k])

    if campo.tipo == "multi":
        rotulos = dict(campo.opcoes)
        escolha = st.multiselect(
            rotulo, [k for k, _ in campo.opcoes], key=chave,
            default=[k for k in (atual or []) if k in rotulos],
            format_func=rotulos.get, placeholder=_NAO_INFORMADO)
        # Lista vazia é "não informado", salvo se já foi respondido "nenhum".
        return escolha if escolha or atual == [] else None

    if campo.tipo == "numero":
        return st.number_input(
            f"{rotulo} ({campo.unidade})" if campo.unidade else rotulo,
            key=chave, value=None if atual is None else float(atual),
            min_value=None if campo.minimo is None else float(campo.minimo),
            max_value=None if campo.maximo is None else float(campo.maximo),
            step=1.0, placeholder=_NAO_INFORMADO)

    if campo.tipo == "bool":
        opcoes = [None, True, False]
        return st.selectbox(
            rotulo, opcoes, key=chave,
            index=opcoes.index(atual) if atual in opcoes else 0,
            format_func=lambda v: (_NAO_INFORMADO if v is None
                                   else "Sim" if v else "Não"))

    if campo.tipo == "texto":
        texto = st.text_input(rotulo, key=chave, value=atual or "",
                              max_chars=pol.MAX_TEXTO)
        return texto.strip() or None

    # alocacao / limites: um número por classe, vazio = não informado
    st.caption(rotulo + (" — as quatro classes precisam somar 100%"
                         if campo.tipo == "alocacao" else
                         " — só as classes que têm limite"))
    colunas = st.columns(len(pol.CLASSES))
    valores = {}
    for col, (classe, nome) in zip(colunas, pol.CLASSES):
        with col:
            v = st.number_input(
                f"{nome} (%)", key=f"{chave}_{classe}",
                value=_float((atual or {}).get(classe)), min_value=0.0,
                max_value=100.0, step=5.0, placeholder="—")
        if v is not None:
            valores[classe] = v
    return valores or None


# -- apoio ---------------------------------------------------------------------

def _float(v):
    return None if v is None else float(v)


def iniciar() -> None:
    """Abre o rascunho e reexecuta. Público: o botão do onboarding usa."""
    try:
        repo.iniciar()
    except repo.TabelaAusente:
        st.error("Não foi possível iniciar a estratégia agora.")
        aviso_lacuna(f"Rode a migration 076 (`{repo.MIGRATION}`) no Supabase.",
                     codigo="tela.estrategia.tabela_ausente")
        return
    except Exception as exc:  # noqa: BLE001
        falha_de_acao("Não foi possível iniciar.", exc)
        return
    st.session_state[_MODO] = _MODO_CHAT
    st.rerun()


def _flash(tipo: str, texto: str) -> None:
    st.session_state[_FLASH] = (tipo, texto)


def _mostrar_flash() -> None:
    item = st.session_state.pop(_FLASH, None)
    if item:
        getattr(st, item[0], st.info)(item[1])
