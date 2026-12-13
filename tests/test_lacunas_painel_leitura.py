"""Leitura da aba 🧭 Restrições em ``core.lacunas.painel``: filtro, contagem,
rótulo e mensagem, as funções que o Streamlit e o app web dividem."""
from core.lacunas import painel


def _i(imp, nat, status, tela="Tela A", msg="", codigo="", **extra):
    return {"impressao": imp, "natureza": nat, "status": status, "tela": tela,
            "ultima_mensagem": msg, "codigo": codigo, **extra}


_ITENS = [
    _i("a", "Restrição", "aberta", msg="Falta Coluna Y", codigo="tela.a.y", reincidente=True),
    _i("b", "Erro", "incerta", tela="Tela B", msg="ValueError"),
    _i("c", "Erro", "legitima", codigo="ERRO.Z"),
    _i("d", "Detalhe técnico", "resolvida", reincidente=True),
    _i("e", "Restrição", "em_pr", tela="Tela B", msg=None, codigo=None),
]


def test_filtro_padrao_e_a_fila_em_aberto_de_restricao_e_erro():
    nat = painel.FILTRO_NATUREZA["Restrição e Erro"]
    st = painel.FILTRO_STATUS[painel.STATUS_EM_ABERTO]
    assert [i["impressao"] for i in painel.filtrar(_ITENS, nat, st)] == ["a", "b", "e"]


def test_conjunto_vazio_nao_filtra_e_tela_restringe():
    assert len(painel.filtrar(_ITENS, (), ())) == len(_ITENS)
    assert [i["impressao"] for i in painel.filtrar(_ITENS, (), (), "Tela B")] == ["b", "e"]


def test_busca_varre_mensagem_e_codigo_sem_caixa_e_aparada():
    assert [i["impressao"] for i in painel.filtrar(_ITENS, (), (), busca="  coluna y ")] == ["a"]
    assert [i["impressao"] for i in painel.filtrar(_ITENS, (), (), busca="erro.z")] == ["c"]
    assert painel.filtrar(_ITENS, (), (), busca="nada-assim") == []


def test_contagens_pendentes_detalhes_e_reincidentes():
    assert painel.contagens(_ITENS) == {"restricoes": 2, "erros": 1, "detalhes": 1, "reincidentes": 1}
    assert [c[1] for c in painel.cards_contagem(_ITENS)] == [2, 1, 1, 1]


def test_rotulo_situacao_e_tom():
    assert painel.rotulo_situacao("aberta") == "🔴 Pendente"
    assert painel.rotulo_situacao("resolvida") == "🟢 Resolvida"
    assert painel.rotulo_situacao("outro") == "outro"
    assert [painel.tom_da_natureza(n) for n in ("Erro", "Restrição", "Detalhe técnico")] == [
        "danger", "warning", "info"]


def test_partes_mensagem_marca_o_negrito_sem_html():
    assert painel.partes_mensagem("Saiu **AAAA3** da carteira") == [
        ("Saiu ", False), ("AAAA3", True), (" da carteira", False)]
    assert painel.partes_mensagem("**<b>x</b>**") == [("<b>x</b>", True)]
    assert painel.partes_mensagem("sem marca") == [("sem marca", False)]
    assert painel.partes_mensagem("") == []


def test_data_curta_no_horario_de_brasilia():
    assert painel.data_curta("2026-10-05T12:00:00+00:00") == "05/10/2026 09:00"
    assert painel.data_curta(None) == "—"
    assert painel.data_curta("") == "—"
    assert painel.data_curta("2026-10-05T12:00") == "2026-10-05T12:00"
