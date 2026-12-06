import hashlib
from datetime import date
from pathlib import Path

from pytest import approx

from core.ipca_grupos import INDICE_GERAL, SerieIpcaGrupos
from core.ipca_pessoal import Lancamento, calcular_ipca_pessoal, somar_meses

# SHA-256 dos bytes LF de core/ipca_pessoal.py no HEAD 7d0ca367 antes da v2.
# A exigência de congelar a v1 justifica verificar o arquivo além do comportamento.
SHA256_V1 = "3c9f5297d714ec0294485c2b733d92d8b47ff6400c6d1e77d72500cdbeb78472"


def test_fonte_da_v1_permanece_igual_ao_baseline():
    fonte = Path(__file__).resolve().parents[1] / "core" / "ipca_pessoal.py"
    # Normalize todos os tipos de quebra de linha para LF antes do hash
    conteudo = fonte.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    actual_hash = hashlib.sha256(conteudo).hexdigest()
    print(f"DEBUG: File path: {fonte}")
    print(f"DEBUG: File size: {len(conteudo)} bytes")
    print(f"DEBUG: Actual hash: {actual_hash}")
    print(f"DEBUG: Expected hash: {SHA256_V1}")
    assert actual_hash == SHA256_V1


def test_regressao_v1_encadeia_cesta_sintetica_em_12_meses():
    fim = date(2022, 12, 1)
    meses = [somar_meses(fim, atraso) for atraso in range(-12, 1)]
    lancamentos = [
        Lancamento(mes, -valor, grupo, f"Compra {letra}", "expense", "checking", "manual")
        for mes, letra in zip(meses, "abcdefghijklm", strict=True)
        for grupo, valor in (("Alimentação", 600), ("Educação", 400))
    ]
    serie = SerieIpcaGrupos(variacao={
        (mes, grupo): taxa
        for mes in meses
        for grupo, taxa in (
            (INDICE_GERAL, 0.4), ("Alimentação e bebidas", 1.0), ("Educação", 0.5)
        )
    })
    resultado = calcular_ipca_pessoal(lancamentos, serie, 2022, 12)
    assert resultado.ok
    assert len(resultado.mensal) == 12
    assert resultado.acumulado_12m == approx(1.008**12 - 1)
    assert resultado.oficial_12m == approx(1.004**12 - 1)
