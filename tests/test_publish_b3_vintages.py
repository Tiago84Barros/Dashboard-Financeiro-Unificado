from scripts.publish_b3_vintages_from_local import COLS, DDL


def test_b3_vintage_snapshot_is_idempotent_and_private():
    assert "CREATE UNIQUE INDEX IF NOT EXISTS uq_metric_vintage_artifact" in DDL
    assert "ENABLE ROW LEVEL SECURITY" in DDL
    assert "REVOKE ALL" in DDL
    assert "TRUNCATE" not in DDL and "DROP TABLE" not in DDL
    assert "availability_quality" in COLS


def test_ddl_nao_recria_o_indice_que_saiu_da_nuvem():
    # idx_metric_vintages_available caiu do Supabase por quase não ser usado;
    # o publicador não pode trazê-lo de volta na próxima rodada.
    assert "idx_metric_vintages_available" not in DDL
    assert "idx_metric_vintages_lookup" in DDL
