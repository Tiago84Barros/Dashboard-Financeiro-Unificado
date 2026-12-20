"""A logo do app web é a mesma do Streamlit.

O app web não lê ``design/assets`` (o Vite só empacota o que está em ``web/``),
então guarda cópias. Este teste impede que as duas marcas se separem: quem
trocar o desenho em ``design/assets`` tem de trocar a cópia do web junto.
"""
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def test_logo_do_menu_e_da_entrada_e_a_do_streamlit():
    assert (RAIZ / "web/src/casca/logo.svg").read_bytes() == (RAIZ / "design/assets/tsb_logo.svg").read_bytes()


def test_icone_da_aba_e_o_do_streamlit():
    assert (RAIZ / "web/public/favicon.svg").read_bytes() == (RAIZ / "design/assets/tsb_icone.svg").read_bytes()
