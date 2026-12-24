"""O commit automático do artefato, contra repositórios git de verdade.

Não há mock de `git` aqui de propósito. O que este módulo promete -- recusar
branch errada, não varrer o índice alheio, não forçar push -- só é verificável
contra o git de verdade, porque é o comportamento do git que está sendo
restringido. Um dublê responderia o que eu tivesse programado nele.

Cada teste monta um repositório descartável com um remoto `--bare` local, então
`git push` acontece mesmo, sem rede e sem tocar o repositório do projeto.
"""
from __future__ import annotations

import subprocess

import pytest

from core.publicacao_git import (
    artefatos_mudados,
    atualizar_main,
    operacao_em_curso,
    publicar_artefatos,
    ramo_atual,
)

ARTEFATO = "data/public/vitrine.json.gz"
MENSAGEM = "chore(fii): republica vitrine"


def _git(raiz, *argumentos):
    proc = subprocess.run(["git", *argumentos], cwd=str(raiz), capture_output=True,
                          text=True, encoding="utf-8", errors="replace", check=False)
    assert proc.returncode == 0, f"git {' '.join(argumentos)}: {proc.stderr}"
    return proc.stdout


def _escrever(raiz, caminho, conteudo):
    destino = raiz / caminho
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(conteudo, encoding="utf-8")


@pytest.fixture
def repositorio(tmp_path):
    """Clone de trabalho na `main`, com remoto `origin` que aceita push."""
    if subprocess.run(["git", "--version"], capture_output=True,
                      check=False).returncode != 0:
        pytest.skip("git não disponível")

    remoto = tmp_path / "remoto.git"
    _git(tmp_path, "init", "--bare", "--initial-branch=main", str(remoto))

    raiz = tmp_path / "trabalho"
    raiz.mkdir()
    _git(raiz, "init", "--initial-branch=main")
    _git(raiz, "config", "user.email", "teste@exemplo.invalid")
    _git(raiz, "config", "user.name", "Teste")
    _git(raiz, "remote", "add", "origin", str(remoto))
    _escrever(raiz, "README.md", "base\n")
    _git(raiz, "add", "README.md")
    _git(raiz, "commit", "-m", "base")
    _git(raiz, "push", "-u", "origin", "main")
    return raiz


def _commits_do_remoto(raiz):
    return _git(raiz, "log", "--format=%s", "origin/main").splitlines()


def test_artefato_novo_e_commitado_e_empurrado(repositorio):
    """O caso que a rotina existe para cobrir: arquivo que ainda não é rastreado.

    Se `artefatos_mudados` olhasse só `git diff HEAD`, um artefato inédito não
    apareceria como mudado e a rotina o pularia calada para sempre.
    """
    _escrever(repositorio, ARTEFATO, "primeira versao")

    resultado = publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM)

    assert resultado.ok and resultado.commitou and resultado.empurrou
    assert resultado.arquivos == (ARTEFATO,)
    _git(repositorio, "fetch", "origin")
    assert _commits_do_remoto(repositorio)[0] == MENSAGEM
    assert (_git(repositorio, "show", f"origin/main:{ARTEFATO}").strip()
            == "primeira versao")


def test_republicacao_leva_o_conteudo_novo(repositorio):
    _escrever(repositorio, ARTEFATO, "as_of_date=2026-09-01")
    publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM)
    _escrever(repositorio, ARTEFATO, "as_of_date=2026-09-02")

    resultado = publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM + " 2")

    assert resultado.ok and resultado.empurrou
    _git(repositorio, "fetch", "origin")
    assert (_git(repositorio, "show", f"origin/main:{ARTEFATO}").strip()
            == "as_of_date=2026-09-02")


def test_artefato_identico_nao_gera_commit_vazio(repositorio):
    """Publicar duas vezes o mesmo conteúdo não pode encher a `main` de ruído."""
    _escrever(repositorio, ARTEFATO, "igual")
    publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM)
    antes = _commits_do_remoto(repositorio)

    resultado = publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM)

    assert resultado.ok and not resultado.commitou
    assert "idêntico" in resultado.motivo
    _git(repositorio, "fetch", "origin")
    assert _commits_do_remoto(repositorio) == antes


def test_diretorio_declarado_leva_particao_nova_mudada_e_removida(repositorio):
    """O corpus RAG declara o diretório: o número de partições varia com o dado.

    Partição removida que não entrasse no commit deixaria na `main` um arquivo
    que o manifesto não descreve, e o DuckDB o leria junto com os demais.
    """
    _escrever(repositorio, "data/public/rag/chunks_A_2025.parquet", "a")
    _escrever(repositorio, "data/public/rag/chunks_B_2025.parquet", "b")
    publicar_artefatos(repositorio, ["data/public/rag"], MENSAGEM)

    (repositorio / "data/public/rag/chunks_A_2025.parquet").unlink()
    _escrever(repositorio, "data/public/rag/chunks_B_2025.parquet", "b2")
    _escrever(repositorio, "data/public/rag/chunks_C_2026.parquet", "c")
    _escrever(repositorio, "data/public/outro.json", "não declarado")

    resultado = publicar_artefatos(repositorio, ["data/public/rag"], MENSAGEM + " 2")

    assert resultado.ok and resultado.empurrou
    assert set(resultado.arquivos) == {"data/public/rag/chunks_A_2025.parquet",
                                       "data/public/rag/chunks_B_2025.parquet",
                                       "data/public/rag/chunks_C_2026.parquet"}
    _git(repositorio, "fetch", "origin")
    no_remoto = _git(repositorio, "ls-tree", "-r", "--name-only", "origin/main").split()
    assert "data/public/rag/chunks_A_2025.parquet" not in no_remoto
    assert "data/public/rag/chunks_C_2026.parquet" in no_remoto
    assert "data/public/outro.json" not in no_remoto


def test_fora_da_main_recusa_e_avisa(repositorio):
    """A Streamlit Cloud publica da `main`.

    Commitar o artefato numa branch de trabalho o esconderia: a `main` seguiria
    com o arquivo velho, e ninguém saberia, porque o commit teria dado certo.
    """
    _git(repositorio, "checkout", "-b", "trabalho")
    _escrever(repositorio, ARTEFATO, "conteudo")

    resultado = publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM)

    assert not resultado.ok and not resultado.commitou
    assert "trabalho" in resultado.motivo and "main" in resultado.motivo
    # E o artefato continua ali, intocado, para ser commitado à mão.
    assert (repositorio / ARTEFATO).exists()
    assert artefatos_mudados(repositorio, [ARTEFATO]) == [ARTEFATO]


def test_merge_pela_metade_recusa(repositorio, tmp_path):
    _escrever(repositorio, "conflito.txt", "versao main\n")
    _git(repositorio, "add", "conflito.txt")
    _git(repositorio, "commit", "-m", "main mexe")
    _git(repositorio, "checkout", "-b", "outro", "HEAD~1")
    _escrever(repositorio, "conflito.txt", "versao outro\n")
    _git(repositorio, "add", "conflito.txt")
    _git(repositorio, "commit", "-m", "outro mexe")
    _git(repositorio, "checkout", "main")
    subprocess.run(["git", "merge", "outro"], cwd=str(repositorio),
                   capture_output=True, check=False)  # conflita de propósito
    assert operacao_em_curso(repositorio) == "merge"
    _escrever(repositorio, ARTEFATO, "conteudo")

    resultado = publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM)

    assert not resultado.ok and not resultado.commitou
    assert "merge" in resultado.motivo


def test_nao_leva_junto_o_que_estava_no_indice(repositorio):
    """A rotina roda de madrugada, sobre a árvore de quem estava trabalhando.

    Se ela usasse `git add -A` ou `git commit -a`, o commit automático levaria
    para a `main` o que a pessoa tinha preparado e ainda não commitou.
    """
    _escrever(repositorio, "meu_trabalho.py", "print('em andamento')\n")
    _git(repositorio, "add", "meu_trabalho.py")
    _escrever(repositorio, "nao_rastreado.txt", "rascunho\n")
    _escrever(repositorio, ARTEFATO, "conteudo")

    resultado = publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM)

    assert resultado.ok and resultado.arquivos == (ARTEFATO,)
    arquivos = _git(repositorio, "show", "--name-only", "--format=", "HEAD")
    assert arquivos.split() == [ARTEFATO]
    # O trabalho da pessoa continua onde estava: preparado, não commitado.
    assert "meu_trabalho.py" in _git(repositorio, "diff", "--cached", "--name-only")
    assert (repositorio / "nao_rastreado.txt").exists()


def test_push_rejeitado_avisa_sem_forcar(repositorio, tmp_path):
    """`main` remota andou. Forçar aqui apagaria o commit de outra pessoa."""
    outro = tmp_path / "outro"
    _git(tmp_path, "clone", str(tmp_path / "remoto.git"), str(outro))
    _git(outro, "config", "user.email", "outro@exemplo.invalid")
    _git(outro, "config", "user.name", "Outro")
    _escrever(outro, "de_outra_pessoa.txt", "commit que nao pode sumir\n")
    _git(outro, "add", "de_outra_pessoa.txt")
    _git(outro, "commit", "-m", "trabalho de outra pessoa")
    _git(outro, "push", "origin", "main")

    _escrever(repositorio, ARTEFATO, "conteudo")
    resultado = publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM)

    assert resultado.commitou and not resultado.empurrou
    assert not resultado.ok
    assert "push falhou" in resultado.resumo()
    # O commit alheio continua sendo a ponta do remoto.
    _git(repositorio, "fetch", "origin")
    assert _commits_do_remoto(repositorio)[0] == "trabalho de outra pessoa"


def test_alvo_sem_artefato_nao_toca_no_git(repositorio):
    """A maioria dos alvos publica só no Supabase; para eles isto é um no-op."""
    resultado = publicar_artefatos(repositorio, [], MENSAGEM)

    assert resultado.ok and not resultado.commitou
    assert resultado.motivo == "alvo não declara artefato"


def test_sem_empurrar_commita_e_para(repositorio):
    _escrever(repositorio, ARTEFATO, "conteudo")

    resultado = publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM,
                                   empurrar=False)

    assert resultado.ok and resultado.commitou and not resultado.empurrou
    assert "NÃO empurrado" in resultado.resumo()
    assert ramo_atual(repositorio) == "main"


# --- atualizar_main: a main local anda só por fast-forward -------------------

def _commit_de_outro(tmp_path, nome, conteudo="de outro\n"):
    """Outro clone empurra um commit: a origin/main anda sem o checkout saber."""
    outro = tmp_path / "outro"
    if not outro.exists():
        _git(tmp_path, "clone", str(tmp_path / "remoto.git"), str(outro))
        _git(outro, "config", "user.email", "outro@exemplo.invalid")
        _git(outro, "config", "user.name", "Outro")
    _git(outro, "pull", "-q", "origin", "main")
    _escrever(outro, nome, conteudo)
    _git(outro, "add", nome)
    _git(outro, "commit", "-m", f"outro mexe em {nome}")
    _git(outro, "push", "origin", "main")


def test_atualizar_main_avanca_quem_ficou_para_tras(repositorio, tmp_path):
    _commit_de_outro(tmp_path, "a.txt")
    _commit_de_outro(tmp_path, "b.txt")
    _escrever(repositorio, "meu_rascunho.txt", "nao rastreado\n")

    resultado = atualizar_main(repositorio)

    assert resultado.ok and resultado.avancou == 2
    assert resultado.pode_publicar and resultado.atras == 0
    assert (repositorio / "b.txt").exists()
    assert (repositorio / "meu_rascunho.txt").exists()
    # Depois de avançar, o artefato chega ao remoto: era o push rejeitado.
    _escrever(repositorio, ARTEFATO, "conteudo")
    assert publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM).empurrou


def test_atualizar_main_em_dia_nao_faz_nada(repositorio):
    resultado = atualizar_main(repositorio)

    assert resultado.ok and resultado.avancou == 0
    assert resultado.pode_publicar
    assert resultado.resumo() == "main local já em dia"


def test_atualizar_main_a_frente_publica(repositorio):
    """O estado normal do checkout da rotina: artefato commitado, push pendente."""
    _escrever(repositorio, ARTEFATO, "conteudo")
    publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM, empurrar=False)

    resultado = atualizar_main(repositorio)

    assert resultado.ok and resultado.pode_publicar
    assert (resultado.frente, resultado.atras) == (1, 0)


def test_atualizar_main_divergente_recusa_sem_reescrever(repositorio, tmp_path):
    _commit_de_outro(tmp_path, "a.txt")
    _escrever(repositorio, ARTEFATO, "conteudo")
    publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM, empurrar=False)
    antes = _git(repositorio, "rev-parse", "HEAD")

    resultado = atualizar_main(repositorio)

    assert not resultado.ok and not resultado.pode_publicar
    assert "1 commit(s) à frente e 1 atrás" in resultado.resumo()
    assert _git(repositorio, "rev-parse", "HEAD") == antes


def test_atualizar_main_nao_sobrescreve_arquivo_modificado(repositorio, tmp_path):
    _commit_de_outro(tmp_path, "README.md", "a origin mudou\n")
    _escrever(repositorio, "README.md", "trabalho local nao commitado\n")

    resultado = atualizar_main(repositorio)

    assert not resultado.ok and not resultado.pode_publicar
    assert "fast-forward recusado" in resultado.resumo()
    # O "Aborting" final do git não diz o que destravar; o arquivo, sim.
    assert "README.md" in resultado.resumo()
    assert ((repositorio / "README.md").read_text(encoding="utf-8")
            == "trabalho local nao commitado\n")


def test_atualizar_main_fora_da_main_em_dia_publica_mas_acusa(repositorio):
    _git(repositorio, "checkout", "-b", "trabalho")

    resultado = atualizar_main(repositorio)

    assert not resultado.ok and "não main" in resultado.resumo()
    assert resultado.pode_publicar


def test_atualizar_main_fora_da_main_atras_bloqueia(repositorio, tmp_path):
    _git(repositorio, "checkout", "-b", "trabalho")
    _commit_de_outro(tmp_path, "a.txt")
    antes = _git(repositorio, "rev-parse", "HEAD")

    resultado = atualizar_main(repositorio)

    assert not resultado.pode_publicar
    assert "faltam 1 commit(s) da origin/main" in resultado.resumo()
    # Ramo de trabalho alheio não é avançado.
    assert _git(repositorio, "rev-parse", "HEAD") == antes


def test_atualizar_main_com_merge_pela_metade_bloqueia(repositorio):
    cabeca = _git(repositorio, "rev-parse", "HEAD")
    (repositorio / ".git" / "MERGE_HEAD").write_text(cabeca, encoding="utf-8")

    resultado = atualizar_main(repositorio)

    assert not resultado.pode_publicar and "merge em andamento" in resultado.resumo()


def test_atualizar_main_sem_rede_bloqueia_depois_das_tentativas(repositorio, tmp_path):
    """Sem fetch não há como saber se a origin andou; os publicadores
    precisariam da rede de todo jeito. Bloqueia, e diz quantas tentativas."""
    _git(repositorio, "remote", "set-url", "origin", str(tmp_path / "sumiu.git"))

    resultado = atualizar_main(repositorio, pausas=(0, 0))

    assert not resultado.pode_publicar
    assert "git fetch falhou (3 tentativa(s))" in resultado.resumo()


def test_atualizar_main_tenta_de_novo_e_fetch_pendurado_nao_derruba(monkeypatch, tmp_path):
    """Rede pela metade pendura em vez de recusar. Exceção aqui mataria a rotina
    antes de ela avisar -- e processo morto não notifica."""
    from core import publicacao_git as pg

    pausas = []
    monkeypatch.setattr(pg.time, "sleep", pausas.append)
    monkeypatch.setattr(pg, "ramo_atual", lambda _r: "main")

    def _git_pendurado(_raiz, *argumentos):
        raise subprocess.TimeoutExpired(["git", *argumentos], pg.TIMEOUT_GIT)

    monkeypatch.setattr(pg, "_git", _git_pendurado)

    resultado = pg.atualizar_main(tmp_path)

    assert pausas == list(pg.PAUSAS_FETCH)
    assert not resultado.pode_publicar
    assert f"{1 + len(pg.PAUSAS_FETCH)} tentativa(s)" in resultado.resumo()


def test_atualizar_main_sem_git_bloqueia_sem_excecao(monkeypatch, tmp_path):
    from core import publicacao_git as pg

    def _sem_git(_raiz, *_argumentos):
        raise FileNotFoundError("git")

    monkeypatch.setattr(pg, "_git", _sem_git)

    resultado = pg.atualizar_main(tmp_path)

    assert not resultado.pode_publicar and "git não respondeu" in resultado.resumo()


# --- push que não responde: 13/11/2026 ----------------------------------------
#
# O commit do corpus RAG (24 parquets, ~147 MB) entrou na main local às 14:58 e
# o push não respondeu em `TIMEOUT_GIT`. A exceção escapou de `_git`, derrubou a
# rotina antes da verificação e da notificação, e o estado já dizia "ok".

def _interceptar_push(monkeypatch, ao_empurrar):
    """Troca só o `push`; o resto do git roda de verdade no repositório."""
    from core import publicacao_git as pg

    real = pg._git
    chamadas = []

    def _git_com_push(raiz, *argumentos, **opcoes):
        chamadas.append((argumentos, opcoes))
        if argumentos[:1] == ("push",):
            return ao_empurrar(real, raiz, argumentos, opcoes)
        return real(raiz, *argumentos, **opcoes)

    monkeypatch.setattr(pg, "_git", _git_com_push)
    return chamadas


def _sem_resposta(argumentos):
    from core import publicacao_git as pg

    return subprocess.CompletedProcess(
        ["git", *argumentos], pg.RC_TIMEOUT, "", f"sem resposta em {pg.TIMEOUT_PUSH} s")


def test_git_sem_resposta_vira_falha_e_nao_excecao(monkeypatch, tmp_path):
    """Exceção aqui mata a rotina antes de ela avisar; processo morto não notifica."""
    from core import publicacao_git as pg

    def _pendura(argv, **opcoes):
        raise subprocess.TimeoutExpired(argv, opcoes["timeout"])

    monkeypatch.setattr(pg.subprocess, "run", _pendura)

    proc = pg._git(tmp_path, "push", "origin", "main", timeout=7)

    assert proc.returncode == pg.RC_TIMEOUT
    assert "sem resposta em 7 s" in proc.stderr


def test_push_tem_prazo_proprio_maior_que_o_dos_outros_comandos(monkeypatch, repositorio):
    from core import publicacao_git as pg

    chamadas = _interceptar_push(
        monkeypatch, lambda real, raiz, argumentos, opcoes: real(raiz, *argumentos, **opcoes))
    _escrever(repositorio, ARTEFATO, "conteudo")

    assert publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM).empurrou
    [opcoes] = [o for a, o in chamadas if a[:1] == ("push",)]
    assert opcoes == {"timeout": pg.TIMEOUT_PUSH}
    assert pg.TIMEOUT_PUSH > pg.TIMEOUT_GIT


def test_push_sem_resposta_que_nao_chegou_e_falha(monkeypatch, repositorio):
    _interceptar_push(monkeypatch, lambda _real, _raiz, argumentos, _o: _sem_resposta(argumentos))
    _escrever(repositorio, ARTEFATO, "conteudo")

    resultado = publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM)

    assert resultado.commitou and not resultado.empurrou and not resultado.ok
    assert "sem resposta" in resultado.resumo()
    assert _commits_do_remoto(repositorio) == ["base"]


def test_push_sem_resposta_que_chegou_conta_como_empurrado(monkeypatch, repositorio):
    """O git pode completar o envio e pendurar depois. A origin é que diz."""
    def _empurra_e_pendura(real, raiz, argumentos, opcoes):
        real(raiz, *argumentos, **opcoes)
        return _sem_resposta(argumentos)

    _interceptar_push(monkeypatch, _empurra_e_pendura)
    _escrever(repositorio, ARTEFATO, "conteudo")

    resultado = publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM)

    assert resultado.ok and resultado.commitou and resultado.empurrou
    assert "sem resposta" in resultado.resumo()
    assert _commits_do_remoto(repositorio)[0] == MENSAGEM


def test_commit_que_ficou_sem_push_sobe_na_execucao_seguinte(repositorio):
    """Antes, artefato idêntico ao da HEAD saía como "nada a fazer", e o commit
    que nunca subiu ficava na main local sem ninguém levar."""
    _escrever(repositorio, ARTEFATO, "conteudo")
    publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM, empurrar=False)

    resultado = publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM)

    assert resultado.ok and not resultado.commitou and resultado.empurrou
    assert resultado.arquivos == (ARTEFATO,)
    assert "empurrado" in resultado.resumo()
    _git(repositorio, "fetch", "origin")
    assert _commits_do_remoto(repositorio)[0] == MENSAGEM


def test_artefato_ja_na_origin_nao_empurra(monkeypatch, repositorio):
    _escrever(repositorio, ARTEFATO, "conteudo")
    assert publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM).empurrou

    chamadas = _interceptar_push(monkeypatch, lambda *_a: pytest.fail("push sem motivo"))
    resultado = publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM)

    assert resultado.ok and not resultado.commitou and not resultado.empurrou
    assert "idêntico" in resultado.motivo
    assert not [a for a, _ in chamadas if a[:1] == ("push",)]


def _interceptar(monkeypatch, comando):
    """Faz `comando` (diff, ls-files...) ficar sem resposta; o resto roda de verdade."""
    from core import publicacao_git as pg

    real = pg._git

    def _git_que_pendura(raiz, *argumentos, **opcoes):
        if argumentos[:1] == (comando,) and "HEAD" in argumentos[:3] + ("HEAD",) \
                and not any(str(a).startswith("origin/") for a in argumentos):
            return _sem_resposta(argumentos)
        return real(raiz, *argumentos, **opcoes)

    monkeypatch.setattr(pg, "_git", _git_que_pendura)


@pytest.mark.parametrize("comando", ["diff", "ls-files"])
def test_deteccao_sem_resposta_nao_vira_artefato_identico(monkeypatch, repositorio, comando):
    """Revisão do PR #743: com o `diff HEAD` sem resposta, a lista vazia dizia
    "nada mudou", a HEAD já igual à origin dava `ok=True` e o alvo virava `ok`
    com o artefato novo fora do commit."""
    _escrever(repositorio, ARTEFATO, "old")
    assert publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM).empurrou
    _escrever(repositorio, ARTEFATO, "new")
    _interceptar(monkeypatch, comando)

    assert artefatos_mudados(repositorio, [ARTEFATO]) is None
    resultado = publicar_artefatos(repositorio, [ARTEFATO], MENSAGEM)

    assert not resultado.ok and not resultado.commitou and not resultado.empurrou
    assert "não deu para saber se o artefato mudou" in resultado.resumo()
    assert _commits_do_remoto(repositorio) == [MENSAGEM, "base"]


def _merge_sem_resposta(monkeypatch, *, conclui):
    """O merge estoura o prazo; `conclui` diz se ele terminou mesmo assim."""
    from core import publicacao_git as pg

    real = pg._git

    def _git_lento(raiz, *argumentos, **opcoes):
        if argumentos[:1] != ("merge",):
            return real(raiz, *argumentos, **opcoes)
        if conclui:
            assert real(raiz, *argumentos, **opcoes).returncode == 0
        return _sem_resposta(argumentos)

    monkeypatch.setattr(pg, "_git", _git_lento)


def test_merge_sem_resposta_que_terminou_conta_como_avanco(monkeypatch, repositorio, tmp_path):
    """24/12/2026: o merge terminou, a rotina não conferiu e bloqueou tudo."""
    _commit_de_outro(tmp_path, "novo.txt")
    _merge_sem_resposta(monkeypatch, conclui=True)

    resultado = atualizar_main(repositorio, pausas=())

    assert resultado.ok and resultado.pode_publicar
    assert resultado.avancou == 1
    assert (repositorio / "novo.txt").exists()


def test_merge_sem_resposta_que_nao_terminou_bloqueia_sem_culpar_arquivo(
        monkeypatch, repositorio, tmp_path):
    _commit_de_outro(tmp_path, "novo.txt")
    _merge_sem_resposta(monkeypatch, conclui=False)

    resultado = atualizar_main(repositorio, pausas=())

    assert not resultado.ok and not resultado.pode_publicar
    assert "não terminou" in resultado.resumo()
    assert "árvore de trabalho" not in resultado.resumo()
