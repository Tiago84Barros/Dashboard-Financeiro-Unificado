"""Os arquivos do servidor apontam para o que existe no repositório.

Unidade do systemd com caminho errado só falha no servidor, às 19:30.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
UNIDADES = ROOT / "nuvem" / "systemd"
SERVICOS = sorted(UNIDADES.glob("*.service"))
AGENDAS = sorted(UNIDADES.glob("*.timer"))


def _exec(servico: Path) -> str:
    return re.search(r"^ExecStart=(.+)$", servico.read_text("utf-8"), re.M).group(1)


@pytest.mark.parametrize("servico", SERVICOS, ids=lambda p: p.name)
def test_comando_existe_e_aceita_as_opcoes(servico):
    comando = _exec(servico)
    modulo = re.search(r" -m ([\w.]+)", comando)
    alvo = (modulo.group(1).replace(".", "/") + ".py" if modulo
            else re.search(r"(?:scripts|nuvem)/[\w/]+\.(?:py|sh)", comando).group(0))
    fonte = (ROOT / alvo).read_text("utf-8")
    for opcao in re.findall(r" (--[\w-]+)", comando):
        assert f'"{opcao}"' in fonte, f"{alvo} não tem {opcao}"


@pytest.mark.parametrize("agenda", AGENDAS, ids=lambda p: p.name)
def test_toda_agenda_tem_servico(agenda):
    assert agenda.with_suffix(".service").is_file()


@pytest.mark.parametrize("servico", SERVICOS, ids=lambda p: p.name)
def test_falha_avisa_exceto_no_proprio_avisador(servico):
    avisa = "OnFailure=dfu-avisa@%n.service" in servico.read_text("utf-8")
    assert avisa is (servico.name != "dfu-avisa@.service")


def test_prazo_da_rotina_diaria_cobre_o_do_orquestrador():
    from scripts.atualizar_vitrines import PRAZO_ROTINA_MIN

    texto = (UNIDADES / "dfu-vitrines.service").read_text("utf-8")
    horas = int(re.search(r"^TimeoutStartSec=(\d+)h$", texto, re.M).group(1))
    assert horas * 60 > PRAZO_ROTINA_MIN


def test_banco_so_atende_a_propria_maquina():
    compose = yaml.safe_load(
        (ROOT / "warehouse" / "docker-compose.nuvem.yml").read_text("utf-8"))
    servico = compose["services"]["warehouse"]
    assert servico["ports"] == ["127.0.0.1:5433:5432"]
    # O código acha o banco por este nome (docker inspect).
    assert servico["container_name"] == "dfu_warehouse"
    assert "changeme" not in servico["environment"]["POSTGRES_PASSWORD"]
