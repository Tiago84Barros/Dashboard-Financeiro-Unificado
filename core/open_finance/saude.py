"""O Open Finance está em dia? Decide o que avisar ao dono.

Lê a última linha de cada carga ligada em ``open_finance.execucoes`` (a função
do Supabase grava uma por carga, às 6h e às 18h) e devolve problemas em texto
simples. Dois canais usam a mesma régua: o vigia (Telegram) e o topo do
Dashboard Geral (API e Streamlit).

O texto leva carga, data e código de erro; nunca valor, descrição ou conta.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from core.config import settings
from core.user_context import user_cache_data
from core.vigia_automacoes import Problema

_FUSO = ZoneInfo("America/Sao_Paulo")
CHAVE_CARGA = "open_finance:Open Finance (carga automática)"
# Um ciclo de 12 h mais folga (cargas às 6h e às 18h, migração 097).
CARGA_PARADA = timedelta(hours=14)
# Mesmo limite da função (HORAS_DESATUALIZADO em index.ts).
BANCO_PARADO = timedelta(hours=36)
DIAS_AVISO_CONSENTIMENTO = 15
# Estados da Pluggy em que só o dono resolve, entrando de novo no banco.
RECONECTAR = frozenset({"LOGIN_ERROR", "WAITING_USER_INPUT"})
_ROTULOS = {"contas": "conta e cartão", "rico": "Rico", "xp": "XP"}
_COMO = "Abra o Meu Pluggy e conecte de novo."

# Vale a última linha de cada carga. ``carga_em_andamento`` só diz que outra
# execução estava rodando ao mesmo tempo: quem fala é a linha dela.
_SQL = """
    WITH cargas AS (
        SELECT 'contas' AS carga FROM open_finance.config
         WHERE id AND modo <> 'desligado' AND (CAST(:uid AS text) IS NULL OR CAST(user_id AS text) = :uid)
        UNION ALL
        SELECT c.id FROM open_finance.custodias c JOIN open_finance.config g ON g.id
         WHERE c.modo <> 'desligado' AND (CAST(:uid AS text) IS NULL OR CAST(g.user_id AS text) = :uid)
    )
    SELECT c.carga, e.executada_em, e.status, e.erro, e.contagens, e.banco_atualizado_em
      FROM cargas c
      LEFT JOIN LATERAL (
        SELECT * FROM open_finance.execucoes x
         WHERE x.carga = c.carga AND x.erro IS DISTINCT FROM 'carga_em_andamento'
         ORDER BY x.id DESC LIMIT 1) e ON true
     ORDER BY c.carga
"""


def _dia(valor: datetime | None) -> str:
    return valor.astimezone(_FUSO).strftime("%d/%m/%Y") if valor else "data desconhecida"


def _data(valor) -> date | None:
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _erro(codigo: str) -> str:
    if codigo in ("falta_credencial", "pluggy_credencial_recusada"):
        return ("a Pluggy recusou a chave de acesso. Confira os dois segredos da "
                "Pluggy no Supabase.")
    if codigo.startswith("pluggy_http_4"):
        return ("a Pluggy não liberou a conexão. Veja no Meu Pluggy se ela ainda "
                f"existe e está ativa ({codigo}).")
    if codigo.startswith("pluggy_"):
        return f"a Pluggy não respondeu direito ({codigo}). Costuma passar na próxima carga."
    return f"a carga falhou ({codigo})."


def _julgar(linha: dict, agora: datetime) -> tuple[str, str] | None:
    """``(assinatura, texto)`` do problema da carga, ou ``None`` se está em dia."""
    quando = linha["executada_em"]
    if quando is None:
        return "nunca", "a carga ainda não rodou nenhuma vez."
    if agora - quando > CARGA_PARADA:
        return (f"parada:{quando.isoformat()}",
                f"a carga automática não roda desde {_dia(quando)}.")
    status = linha["status"]
    if status == "erro":
        codigo = str(linha["erro"] or "sem código")
        return f"erro:{codigo}", _erro(codigo)
    contagens = linha["contagens"] or {}
    conexao = contagens.get("conexao") or {}
    estado = conexao.get("status")
    banco = linha["banco_atualizado_em"]
    if estado in RECONECTAR:
        return f"reconectar:{estado}", f"a conexão com o banco parou. {_COMO}"
    vence = _data(conexao.get("consentimento_ate"))
    hoje = agora.astimezone(_FUSO).date()
    if vence and vence < hoje:
        return (f"consentimento:{vence}",
                f"a autorização venceu em {vence:%d/%m/%Y}. {_COMO}")
    if status == "travado":
        return ("travado", "a carga trouxe lançamentos novos demais e parou por "
                           "segurança. Nada foi gravado; é preciso conferir.")
    if status == "vazio":
        return "vazio", f"o banco não mandou nenhum dado. Se continuar amanhã: {_COMO}"
    if banco is None or quando - banco > BANCO_PARADO:
        return (f"banco:{banco.isoformat() if banco else '-'}",
                f"o banco não manda dados novos desde {_dia(banco)}. {_COMO}")
    if status == "desatualizado" and contagens.get("posicoes_sem_valor"):
        # Vale mesmo com o banco atualizando: a carga segurou a carteira anterior.
        return "sem_valor", "a corretora mandou investimento sem valor. A carteira pode estar incompleta."
    if status == "desatualizado" and estado != "UPDATING":
        return (f"incompleto:{estado or '-'}",
                "a última atualização do banco veio incompleta. Se continuar amanhã: " + _COMO)
    if vence and (vence - hoje).days <= DIAS_AVISO_CONSENTIMENTO:
        return (f"consentimento:{vence}",
                f"a autorização vence em {vence:%d/%m/%Y}. Renove no Meu Pluggy antes disso.")
    return None


def _mantidas(linha: dict, nome: str) -> Problema | None:
    """Papel que a corretora deixou de listar sem venda: as cotas na tela são antigas."""
    contagens = linha["contagens"] or {}
    n = contagens.get("posicoes_mantidas")
    if not n:
        return None
    desde = _data(contagens.get("mantidas_desde"))
    visto = f"em {desde:%d/%m/%Y}" if desde else "antes"
    texto = (f"1 papel sumiu da lista da corretora sem venda registrada. A carteira mantém as cotas vistas {visto}."
             if n == 1 else
             f"{n} papéis sumiram da lista da corretora sem venda registrada. A carteira mantém as últimas "
             f"cotas vistas, a mais antiga {visto}.")
    return Problema(f"open_finance:{nome}:mantidas", f"mantidas:{n}:{desde or '-'}",
                    f"{nome}: {texto} Confira na corretora.")


def problemas_open_finance(linhas: list[dict], agora: datetime
                           ) -> tuple[list[Problema], set[str]]:
    """Puro. ``(problemas, verificados)``, no contrato de ``core.vigia_automacoes``."""
    if not linhas:
        return [], set()
    ultimas = [li["executada_em"] for li in linhas]
    if all(u is None or agora - u > CARGA_PARADA for u in ultimas):
        # Nenhuma rodou: é um problema só, e o estado de cada banco é desconhecido.
        ultima = max((u for u in ultimas if u), default=None)
        desde = f"não roda desde {_dia(ultima)}" if ultima else "ainda não rodou nenhuma vez"
        return [Problema(CHAVE_CARGA, f"parada:{ultima.isoformat() if ultima else '-'}",
                         f"Open Finance: a carga automática {desde}. O problema está no "
                         "Supabase, não nos bancos.")], {CHAVE_CARGA}
    problemas, verificados = [], {CHAVE_CARGA}
    for linha in linhas:
        nome = f"Open Finance ({_ROTULOS.get(linha['carga'], linha['carga'])})"
        chave = f"open_finance:{nome}"
        verificados.add(chave)
        if achado := _julgar(linha, agora):
            problemas.append(Problema(chave, achado[0], f"{nome}: {achado[1]}"))
        # À parte: não some atrás de outro problema. Carga que falhou não traz a
        # contagem, e o que já foi avisado não vira "resolvido" por isso.
        if "posicoes_mantidas" in (linha["contagens"] or {}):
            verificados.add(f"{chave}:mantidas")
            if mantidas := _mantidas(linha, nome):
                problemas.append(mantidas)
    return problemas, verificados


def ler_execucoes(engine, uid: str | None = None) -> list[dict]:
    """Última execução de cada carga ligada; com ``uid``, só se ele for o dono."""
    from sqlalchemy import text

    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(text(_SQL), {"uid": uid}).mappings()]


@user_cache_data(ttl=300)
def get_alertas_open_finance() -> list[str]:
    """Textos para a tela, só ao dono das conexões. Falha de leitura sobe."""
    if settings.MOCK_MODE:
        return []
    from core.database import get_engine

    engine = get_engine()
    if engine is None or not settings.OWNER_USER_ID:
        raise RuntimeError("Banco ou usuário indisponível.")
    linhas = ler_execucoes(engine, str(settings.OWNER_USER_ID))
    return [p.texto for p in problemas_open_finance(linhas, datetime.now(timezone.utc))[0]]
