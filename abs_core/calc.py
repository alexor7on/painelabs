"""Regras de cálculo do ABS. Funções puras: recebem tabelas (DataFrames) e devolvem tabelas."""
from __future__ import annotations

import calendar as pycal
import datetime as dt
from collections import defaultdict

import numpy as np
import pandas as pd

from .config import JORNADA_MIN_PADRAO, JUST_I, JUST_J, JUST_N, TIPOS

UM_DIA = dt.timedelta(days=1)


def daterange(a: dt.date, b: dt.date):
    d = a
    while d <= b:
        yield d
        d += UM_DIA


def limites_mes(ano: int, mes: int) -> tuple[dt.date, dt.date]:
    return dt.date(ano, mes, 1), dt.date(ano, mes, pycal.monthrange(ano, mes)[1])


def _d(x):
    return x if isinstance(x, dt.date) and not pd.isna(x) else None


class Calendar:
    """Responde 'este dia conta como dia de trabalho para esta pessoa?'."""

    def __init__(self, assistants, team_history, exceptions, vacations):
        self.assist = {int(r.id): r for r in assistants.itertuples()}
        self._hist: dict[int, list[tuple[dt.date, int]]] = defaultdict(list)
        for r in team_history.itertuples():
            self._hist[int(r.assistant_id)].append((r.data_inicio, int(r.team_id)))
        for lst in self._hist.values():
            lst.sort()
        self.global_off: dict[dt.date, str] = {}
        self.team_off: dict[tuple[int, dt.date], str] = {}
        self.person_off: dict[tuple[int, dt.date], str] = {}
        for r in exceptions.itertuples():
            nome = r.nome or r.tipo
            for d in daterange(r.data_inicio, r.data_fim):
                if r.escopo == "Todos":
                    self.global_off.setdefault(d, nome)
                elif r.escopo == "Equipe" and not pd.isna(r.team_id):
                    self.team_off.setdefault((int(r.team_id), d), nome)
                elif r.escopo == "Assistente" and not pd.isna(r.assistant_id):
                    self.person_off.setdefault((int(r.assistant_id), d), nome)
        for r in vacations.itertuples():
            for d in daterange(r.data_inicio, r.data_fim):
                self.person_off[(int(r.assistant_id), d)] = "Férias"

    def team_on(self, aid: int, d: dt.date):
        hist = self._hist.get(aid)
        if not hist:
            return None
        team = hist[0][1]
        for inicio, tid in hist:
            if inicio <= d:
                team = tid
            else:
                break
        return team

    def team_day_off_reason(self, team_id: int, d: dt.date):
        if d.weekday() >= 5:
            return "fim de semana"
        if d in self.global_off:
            return self.global_off[d]
        return self.team_off.get((team_id, d))

    def off_reason(self, aid: int, d: dt.date):
        """None = dia previsto de trabalho. Caso contrário, o motivo (texto para mostrar ao usuário)."""
        a = self.assist.get(aid)
        if a is None:
            return "assistente não encontrado"
        if d.weekday() >= 5:
            return "fim de semana"
        entrada, saida = _d(a.data_entrada), _d(a.data_saida)
        if entrada and d < entrada:
            return "antes da data de entrada"
        if saida and d > saida:
            return "depois da data de saída"
        if d in self.global_off:
            return self.global_off[d]
        tid = self.team_on(aid, d)
        if tid is not None and (tid, d) in self.team_off:
            return self.team_off[(tid, d)]
        return self.person_off.get((aid, d))

    def expected_days(self, start: dt.date, end: dt.date) -> pd.DataFrame:
        rows = []
        for aid in self.assist:
            for d in daterange(start, end):
                if self.off_reason(aid, d) is None:
                    rows.append((aid, d, self.team_on(aid, d)))
        return pd.DataFrame(rows, columns=["assistant_id", "data", "team_id"])

    def team_workdays(self, team_id: int, start: dt.date, end: dt.date) -> list[dt.date]:
        return [d for d in daterange(start, end) if self.team_day_off_reason(team_id, d) is None]


SOMAS = ["previstos", "dias_abs", "minutos", "intra_dias", "abs_total", "verde", "amarelo", "vermelho"]


def montar_base(cal: Calendar, occurrences: pd.DataFrame, reviewed: pd.DataFrame,
                start: dt.date, end: dt.date, jornada: int = JORNADA_MIN_PADRAO,
                somente_revisados: bool = True, hoje: dt.date | None = None):
    """Devolve (base, ignoradas).
    base: uma linha por (assistente, equipe) com dias previstos e ausências.
    ignoradas: ocorrências que não entram na conta e por quê (dia não revisado, férias, feriado...)."""
    hoje = hoje or dt.date.today()
    esperados = cal.expected_days(start, end)
    todos = {(int(a), d): t for a, d, t in zip(esperados.assistant_id, esperados.data, esperados.team_id)}
    if somente_revisados:
        rev = {(int(t), d) for t, d in zip(reviewed.team_id, reviewed.data)}
        contados = {k: t for k, t in todos.items() if (t, k[1]) in rev}
    else:
        contados = {k: t for k, t in todos.items() if k[1] <= hoje}

    acc = defaultdict(lambda: dict.fromkeys(SOMAS, 0.0))
    for (aid, _d_), tid in contados.items():
        acc[(aid, tid)]["previstos"] += 1

    ignoradas = []
    por_dia = defaultdict(list)
    for r in occurrences.itertuples():
        if not (start <= r.data <= end):
            continue
        key = (int(r.assistant_id), r.data)
        if key in contados:
            por_dia[key].append(r)
            continue
        if key in todos:
            motivo = "dia ainda não revisado" if somente_revisados else "data futura"
        else:
            motivo = cal.off_reason(*key) or "fora do período"
        ignoradas.append({"id": r.id, "assistant_id": r.assistant_id, "data": r.data, "tipo": r.tipo, "motivo": motivo})

    for key, lista in por_dia.items():
        pesos = []
        for r in lista:
            if TIPOS[r.tipo]["kind"] == "dia":
                pesos.append((r, 1.0, 0))
            else:
                m = int(r.minutos or 0)
                pesos.append((r, m / jornada, m))
        total = sum(p for _, p, _ in pesos)
        escala = 1.0 if total <= 1 else 1.0 / total  # um dia nunca vale mais que 1
        linha = acc[(key[0], contados[key])]
        for r, peso, minutos in pesos:
            v = peso * escala
            linha["abs_total"] += v
            if TIPOS[r.tipo]["kind"] == "dia":
                linha["dias_abs"] += v
            else:
                linha["intra_dias"] += v
                linha["minutos"] += minutos
            chave = {JUST_J: "verde", JUST_I: "vermelho", JUST_N: "amarelo"}[r.justificativa]
            linha[chave] += v

    rows = []
    for (aid, tid), v in acc.items():
        a = cal.assist[aid]
        rows.append({"assistant_id": aid, "nome": a.nome, "contrato": a.tipo, "team_id": tid, **v})
    base = pd.DataFrame(rows, columns=["assistant_id", "nome", "contrato", "team_id", *SOMAS])
    return base, pd.DataFrame(ignoradas, columns=["id", "assistant_id", "data", "tipo", "motivo"])


def _pcts(df: pd.DataFrame) -> pd.DataFrame:
    prev = df["previstos"].astype(float)
    ok = prev > 0
    for novo, col in [("abs_dias_pct", "dias_abs"), ("intra_pct", "intra_dias"), ("abs_total_pct", "abs_total"),
                      ("verde_pct", "verde"), ("amarelo_pct", "amarelo"), ("vermelho_pct", "vermelho")]:
        df[novo] = np.where(ok, df[col].astype(float) / prev.where(ok, 1.0), np.nan)
    return df


def filtrar_recorte(base: pd.DataFrame, recorte: str = "Geral") -> pd.DataFrame:
    if recorte == "Fixos":
        return base[base["contrato"] == "Fixo"]
    if recorte == "Temporários":
        return base[base["contrato"] == "Temporário"]
    return base


def agregar(base: pd.DataFrame, por: list[str] | None, recorte: str = "Geral") -> pd.DataFrame:
    """Soma numeradores e denominadores antes de dividir (não faz média de percentuais).
    por=None devolve uma linha única com o total da operação."""
    df = filtrar_recorte(base, recorte)
    if por:
        out = df.groupby(por, as_index=False)[SOMAS].sum()
    else:
        out = pd.DataFrame([df[SOMAS].sum()]) if len(df) else pd.DataFrame([dict.fromkeys(SOMAS, 0.0)])
    return _pcts(out)


def dias_pendentes(cal: Calendar, reviewed: pd.DataFrame, team_id: int,
                   start: dt.date, end: dt.date, hoje: dt.date | None = None) -> list[dt.date]:
    """Dias úteis da equipe até hoje que ainda não foram marcados como revisados."""
    hoje = hoje or dt.date.today()
    feitos = {d for t, d in zip(reviewed.team_id, reviewed.data) if int(t) == team_id}
    return [d for d in cal.team_workdays(team_id, start, min(end, hoje)) if d not in feitos]
