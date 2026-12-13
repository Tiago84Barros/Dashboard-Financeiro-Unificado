"""Enxugar a nuvem: o script só apaga o que tem cópia conferida e nunca toca o que o app lê."""
from scripts import enxugar_supabase_nuvem as e


def test_so_tabelas_que_o_app_nao_le_ou_pouco_travam_entram_no_vacuum():
    # calculated_metrics e historical_prices da B3 são lidas o tempo todo pelo
    # app publicado: VACUUM FULL as travaria para leitura por quase nada.
    assert "market.calculated_metrics" not in e.VACUUM_FULL
    assert "market.historical_prices" not in e.VACUUM_FULL
    assert "market.brapi_raw_payloads" in e.VACUUM_FULL


def test_nao_ha_tabela_de_controle_financeiro_ou_investimento_no_escopo():
    # Exceção pedida pelo usuário: finanças e investimentos ficam no Supabase.
    alvos = (list(e.VACUUM_FULL) + list(e.INDICES_SEM_USO)
             + list(e.INDICES_POUCO_USADOS)
             + [e.BACKUP_NUVEM, e.BACKUP_LOCAL])
    assert not [a for a in alvos if "transactions" in a or "bank_" in a
                or "investment" in a or "portfolio" in a]


def test_so_indice_comum_cai_nunca_pk_nem_unico_sem_gemeo():
    # A lista fixa não tem índice único; o único que cai tem gêmeo idêntico.
    schema, cai, fica = e.INDICE_UNICO_DUPLICADO
    assert cai != fica


class _Linha:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class _Resultado:
    def __init__(self, linha):
        self._linha = linha

    def first(self):
        return self._linha


class _Conexao:
    def __init__(self, linha):
        self._linha = linha

    def execute(self, *_a, **_k):
        return _Resultado(self._linha)


def test_indice_usado_ou_unico_ou_pk_nao_cai():
    sem_uso = _Linha(idx_scan=0, indisunique=False, indisprimary=False)
    assert e._indice_ainda_sem_uso(_Conexao(sem_uso), "public.x")
    for mudanca in ({"idx_scan": 3}, {"indisunique": True}, {"indisprimary": True}):
        linha = _Linha(**{**sem_uso.__dict__, **mudanca})
        assert not e._indice_ainda_sem_uso(_Conexao(linha), "public.x")
    assert not e._indice_ainda_sem_uso(_Conexao(None), "public.x")


def test_indice_pouco_usado_cai_so_ate_o_uso_medido():
    # Uso novo depois da medição de 12/12/2026 = alguém passou a precisar dele.
    linha = _Linha(idx_scan=15, indisunique=False, indisprimary=False)
    assert e._indice_ainda_sem_uso(_Conexao(linha), "market.x", teto=15)
    mais = _Linha(idx_scan=16, indisunique=False, indisprimary=False)
    assert not e._indice_ainda_sem_uso(_Conexao(mais), "market.x", teto=15)
    # Sem teto, a regra antiga vale: só cai o que nunca foi lido.
    assert not e._indice_ainda_sem_uso(_Conexao(linha), "market.x")


def test_indices_pouco_usados_sao_os_dois_medidos_e_nenhum_e_unico():
    assert e.INDICES_POUCO_USADOS == {
        "market.idx_calcmetric_conf": 1,
        "market.idx_metric_vintages_available": 15,
    }
    assert not set(e.INDICES_POUCO_USADOS) & set(e.INDICES_SEM_USO)


class _Escalar:
    def __init__(self, v):
        self._v = v

    def scalar(self):
        return self._v


class _LocalFalso:
    """Engine falsa: `existe` diz se a cópia antiga já está no armazém."""

    def __init__(self, existe):
        self._existe = existe

    def connect(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False

    def execute(self, *_a, **_k):
        return _Escalar(self._existe)


def test_copia_nova_nunca_sobrescreve_a_antiga():
    # Primeira rodada usa o nome base; as seguintes ganham sufixo de data.
    assert e._destino_novo(_LocalFalso(False)) == e.BACKUP_LOCAL
    outro = e._destino_novo(_LocalFalso(True))
    assert outro != e.BACKUP_LOCAL and outro.startswith(e.BACKUP_LOCAL + "_")


def test_copia_roda_com_a_tabela_travada_e_sem_dropar_o_arquivo():
    import inspect
    fonte = inspect.getsource(e._arquivar_e_remover_backup)
    # Trava antes de ler, e o DROP da nuvem vem depois da conferência.
    assert fonte.index("LOCK TABLE") < fonte.index("_assinatura(c, BACKUP_NUVEM)")
    assert fonte.index("raise _CopiaDiverge") < fonte.index("DROP TABLE {BACKUP_NUVEM}")
    # O arquivo do armazém jamais é apagado.
    assert "DROP TABLE IF EXISTS" not in fonte


def test_estatistica_zerada_impede_queda_de_indice():
    # Depois de um reset, idx_scan baixo não prova desuso.
    assert e._estatistica_zerada(_LocalFalso(True))
    assert not e._estatistica_zerada(_LocalFalso(None))
    import inspect
    fonte = inspect.getsource(e.executar)
    assert 'if rel["estatistica_zerada"]' in fonte


def test_indice_cai_sem_travar_a_tabela_que_o_app_le():
    import inspect
    fonte = inspect.getsource(e.executar)
    assert "DROP INDEX CONCURRENTLY IF EXISTS {ind}" in fonte
