"""Funções compartilhadas pelas telas."""
import datetime as dt
import os

import streamlit as st

from abs_core.config import MESES_PT, TIPOS
from abs_core.services import Service
from abs_core.store import Store

EMOJI_JUST = {"Justificada": "🟢 Justificada", "Injustificada": "🔴 Injustificada", "Neutra": "🟡 Sem classificação"}


def cfg(nome: str, padrao=None):
    """Lê configuração do ambiente ou dos segredos do Streamlit (nunca do código)."""
    v = os.environ.get(nome)
    if v is None:
        try:
            v = st.secrets.get(nome)
        except Exception:
            v = None
    return padrao if v is None else v


@st.cache_resource
def get_service() -> Service:
    return Service(Store(cfg("ABS_DB_PATH", "abs.db")))


def mascara(df, valores) -> "pd.Series":
    """Filtro booleano seguro: funciona mesmo com tabela vazia (uma lista vazia, sozinha, selecionaria colunas)."""
    import pandas as pd
    return pd.Series(list(valores), index=df.index, dtype=bool)


def ator_atual():
    return st.session_state["ator"]


def nome_mes(ano: int, mes: int) -> str:
    return f"{MESES_PT[mes - 1]} de {ano}"


def equipes_permitidas(sv: Service, ator) -> dict[int, str]:
    t = sv.store.table("teams")
    t = t[t.ativo == 1]
    todas = {int(r.id): r.nome for r in t.itertuples()}
    if ator.global_:
        return todas
    if ator.papel == "tl" and ator.team_id in todas:
        return {ator.team_id: todas[ator.team_id]}
    return {}


def meses_disponiveis(sv: Service) -> list[tuple[int, int]]:
    hoje = sv.hoje()
    datas = []
    for tabela, col in (("reviewed_days", "data"), ("occurrences", "data"), ("assistants", "data_entrada")):
        t = sv.store.table(tabela)
        datas += [d for d in t[col] if d is not None]
    inicio = min(datas) if datas else hoje
    inicio = min(inicio, hoje)
    out, a, m = [], inicio.year, inicio.month
    while (a, m) <= (hoje.year, hoje.month):
        out.append((a, m))
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return out


def meses_ate(sv, ano, mes, n=6):
    out, a, m = [], ano, mes
    for _ in range(n):
        out.append((a, m))
        a, m = (a - 1, 12) if m == 1 else (a, m - 1)
    return out[::-1]


def assistentes_da_equipe(cal, team_id: int, data: dt.date) -> dict[int, str]:
    """Assistentes que estavam na equipe nessa data e com contrato vigente."""
    out = {}
    for aid, a in cal.assist.items():
        if cal.team_on(aid, data) != team_id:
            continue
        if cal.off_reason(aid, data) in ("antes da data de entrada", "depois da data de saída"):
            continue
        out[aid] = a.nome
    return dict(sorted(out.items(), key=lambda kv: kv[1].lower()))


def erro_amigavel(exc: Exception) -> None:
    from abs_core.services import ServiceError
    if isinstance(exc, ServiceError):
        st.error(str(exc))
    else:  # erro inesperado: não expõe detalhes técnicos ao usuário
        st.error("Algo deu errado ao salvar. Tente novamente; se continuar, avise a coordenação.")
        print(f"[erro] {type(exc).__name__}: {exc}")


def seguro_excel(v):
    """Evita injeção de fórmula ao abrir no Excel: texto que começa com = + - @ vira texto literal."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v
    return v
