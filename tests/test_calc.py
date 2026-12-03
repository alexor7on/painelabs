"""Cenário de março/2026 (sem feriados reais), contas feitas à mão.
Jornada = 540 min. Semana 1: 2-6/mar, semana 2: 9-13/mar."""
import datetime as dt

import pandas as pd
import pytest

from abs_core import calc

D = dt.date
INI, FIM = D(2026, 3, 2), D(2026, 3, 13)  # as duas semanas do cenário


def df(cols, rows):
    return pd.DataFrame(rows, columns=cols, dtype=object)


@pytest.fixture
def cenario():
    assistants = df(["id", "nome", "tipo", "data_entrada", "data_saida"],
                    [[1, "Ana", "Fixo", None, None], [2, "Bia", "Temporário", None, None]])
    hist = df(["assistant_id", "team_id", "data_inicio"], [[1, 1, D(2000, 1, 1)], [2, 1, D(2000, 1, 1)]])
    exc = df(["tipo", "nome", "data_inicio", "data_fim", "escopo", "team_id", "assistant_id"], [
        ["Feriado", "Feriado teste", D(2026, 3, 13), D(2026, 3, 13), "Todos", None, None],
        ["Folga", "Folga Bia", D(2026, 3, 12), D(2026, 3, 12), "Assistente", None, 2],
    ])
    vac = df(["assistant_id", "data_inicio", "data_fim"], [[2, D(2026, 3, 10), D(2026, 3, 11)]])
    occ = df(["id", "assistant_id", "data", "tipo", "minutos", "justificativa"], [
        [1, 1, D(2026, 3, 3), "Atestado", None, "Justificada"],
        [2, 1, D(2026, 3, 4), "Atraso", 54, "Justificada"],
        [3, 1, D(2026, 3, 5), "Atraso", 27, "Injustificada"],
        [4, 1, D(2026, 3, 6), "Problema com internet", 54, "Neutra"],
        [5, 2, D(2026, 3, 9), "Falta injustificada", None, "Injustificada"],
        [6, 2, D(2026, 3, 13), "Atestado", None, "Justificada"],           # em feriado
        [7, 2, D(2026, 3, 10), "Falta justificada", None, "Justificada"],  # em férias
    ])
    dias_uteis = [D(2026, 3, d) for d in (2, 3, 4, 5, 6, 9, 10, 11, 12)]
    rev = df(["team_id", "data"], [[1, d] for d in dias_uteis])
    return assistants, hist, exc, vac, occ, rev


def cal_de(c):
    a, h, e, v, *_ = c
    return calc.Calendar(a, h, e, v)


def test_dias_previstos_descontam_feriado_ferias_e_folga(cenario):
    exp = cal_de(cenario).expected_days(INI, FIM)
    por = exp.groupby("assistant_id").size().to_dict()
    assert por == {1: 9, 2: 6}  # Ana: 10 dias úteis - feriado 13; Bia: ainda - férias 10,11 - folga 12


def test_indicadores_da_operacao(cenario):
    _, _, _, _, occ, rev = cenario
    base, ignoradas = calc.montar_base(cal_de(cenario), occ, rev, INI, FIM, 540)
    tot = calc.agregar(base, None).iloc[0]
    assert tot.previstos == 15
    assert tot.dias_abs == pytest.approx(2.0)           # atestado + falta
    assert tot.minutos == 135
    assert tot.intra_dias == pytest.approx(0.25)        # 135/540
    assert tot.abs_total == pytest.approx(2.25)
    assert tot.abs_total_pct == pytest.approx(0.15)
    assert tot.abs_dias_pct == pytest.approx(2 / 15)
    assert tot.intra_pct == pytest.approx(0.25 / 15)


def test_cores_verde_amarelo_vermelho(cenario):
    _, _, _, _, occ, rev = cenario
    base, _ = calc.montar_base(cal_de(cenario), occ, rev, INI, FIM, 540)
    tot = calc.agregar(base, None).iloc[0]
    assert tot.verde == pytest.approx(1.0 + 0.1)        # atestado + atraso justificado
    assert tot.vermelho == pytest.approx(0.05 + 1.0)    # atraso injustificado + falta
    assert tot.amarelo == pytest.approx(0.1)            # internet
    assert tot.verde + tot.amarelo + tot.vermelho == pytest.approx(tot.abs_total)


def test_recortes_fixos_e_temporarios(cenario):
    _, _, _, _, occ, rev = cenario
    base, _ = calc.montar_base(cal_de(cenario), occ, rev, INI, FIM, 540)
    fixos = calc.agregar(base, None, "Fixos").iloc[0]
    temp = calc.agregar(base, None, "Temporários").iloc[0]
    assert fixos.abs_total_pct == pytest.approx(1.25 / 9)
    assert temp.abs_total_pct == pytest.approx(1 / 6)


def test_ocorrencias_em_dia_sem_trabalho_sao_ignoradas_com_motivo(cenario):
    _, _, _, _, occ, rev = cenario
    _, ign = calc.montar_base(cal_de(cenario), occ, rev, INI, FIM, 540)
    motivos = dict(zip(ign.id, ign.motivo))
    assert motivos == {6: "Feriado teste", 7: "Férias"}


def test_dia_nao_revisado_nao_entra_na_conta(cenario):
    _, _, _, _, occ, rev = cenario
    rev = rev[rev.data != D(2026, 3, 5)]  # a TL ainda não revisou 05/03
    base, ign = calc.montar_base(cal_de(cenario), occ, rev, INI, FIM, 540)
    tot = calc.agregar(base, None).iloc[0]
    assert tot.previstos == 13                        # 15 menos os 2 assistentes em 05/03
    assert tot.vermelho == pytest.approx(1.0)         # o atraso injustificado de 05/03 saiu
    assert dict(zip(ign.id, ign.motivo))[3] == "dia ainda não revisado"


def test_modo_provisorio_inclui_dias_nao_revisados(cenario):
    _, _, _, _, occ, _ = cenario
    vazio = df(["team_id", "data"], [])
    base, _ = calc.montar_base(cal_de(cenario), occ, vazio, INI, FIM, 540,
                               somente_revisados=False, hoje=D(2026, 3, 13))
    assert calc.agregar(base, None).iloc[0].previstos == 15


def test_minutos_de_um_dia_nunca_passam_de_um_dia(cenario):
    a, h, e, v, _, rev = cenario
    occ = df(["id", "assistant_id", "data", "tipo", "minutos", "justificativa"], [
        [1, 1, D(2026, 3, 2), "Atraso", 400, "Injustificada"],
        [2, 1, D(2026, 3, 2), "Saiu mais cedo", 400, "Justificada"]])
    base, _ = calc.montar_base(calc.Calendar(a, h, e, v), occ, rev, INI, FIM, 540)
    assert calc.agregar(base, None).iloc[0].abs_total == pytest.approx(1.0)


def test_transferencia_de_equipe_atribui_cada_dia_a_equipe_da_epoca(cenario):
    a, h, e, v, occ, rev = cenario
    h = pd.concat([h, df(["assistant_id", "team_id", "data_inicio"], [[2, 2, D(2026, 3, 9)]])], ignore_index=True)
    rev = pd.concat([rev, df(["team_id", "data"], [[2, D(2026, 3, 9)]])], ignore_index=True)
    base, _ = calc.montar_base(calc.Calendar(a, h, e, v), occ, rev, INI, FIM, 540)
    por_eq = calc.agregar(base, ["team_id"]).set_index("team_id")
    assert por_eq.loc[2].previstos == 1 and por_eq.loc[2].dias_abs == pytest.approx(1.0)   # falta de 09/03 foi na equipe 2
    assert por_eq.loc[1].dias_abs == pytest.approx(1.0)                                    # só o atestado da Ana


def test_contrato_encerrado_nao_gera_dias_previstos(cenario):
    a, h, e, v, occ, rev = cenario
    a = a.copy()
    a.loc[a.id == 2, "data_saida"] = D(2026, 3, 6)
    exp = calc.Calendar(a, h, e, v).expected_days(INI, FIM)
    assert (exp.assistant_id == 2).sum() == 5


def test_dias_pendentes(cenario):
    _, _, _, _, _, rev = cenario
    rev = rev[~rev.data.isin([D(2026, 3, 5), D(2026, 3, 6)])]
    pend = calc.dias_pendentes(cal_de(cenario), rev, 1, INI, FIM, hoje=D(2026, 3, 6))
    assert pend == [D(2026, 3, 5), D(2026, 3, 6)]
