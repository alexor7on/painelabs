"""Importador testado com uma planilha FICTÍCIA no mesmo formato da real (nenhum dado de pessoa real)."""
import datetime as dt

import openpyxl
import pytest

from abs_core import calc, importer
from abs_core.store import Store

D = dt.date
P, F = "Presença", "Folga"


def linha(equipe, nome, ano, mes, dias_no_mes, mudancas=None, preencher_ate=None):
    mudancas = mudancas or {}
    vals = []
    for dia in range(1, 31 + 1):
        if dia > dias_no_mes:
            vals.append("")
            continue
        d = D(ano, mes, dia)
        if preencher_ate and dia > preencher_ate:
            vals.append(mudancas.get(dia, ""))
        else:
            vals.append(mudancas.get(dia, F if d.weekday() >= 5 else P))
    return [equipe, nome, *vals, "0", "0", "1", "0,00%"]


def aba(ano, mes, nome_mes, pessoas):
    dias = [str(i) for i in range(1, 32)]
    return [["CONTROLE DE ABS - OPERAÇÃO"], ["Mês/Ano de referência:", f"{nome_mes}/{ano}"], [],
            ["Team Leader", "Assistente", *dias, "Total Falta", "Total Atestado", "Dias Considerados", "% ABS"],
            *pessoas, [], ["CÁLCULO DE ABS POR EQUIPE E GERAL DA OPERAÇÃO"], ["Equipe (Team Leader)", "Nº Assistentes"]]


@pytest.fixture
def folhas():
    marco = aba(2026, 3, "março", [
        linha("Eq1", "Ana Teste", 2026, 3, 31, {3: "Atestado", 7: "Atestado", 8: "Atestado",
                                                9: "Intrajornada Entrada mais tarde",
                                                **{d: "Ferias" for d in (16, 17, 18, 19, 20, 21, 22, 23)}}),
        linha("Eq1", "Bia Teste", 2026, 3, 31, {d: "Desligamento " for d in range(25, 32)}),
        linha("Eq2", "Caio Teste", 2026, 3, 31, {11: "Declaração de Horas", 12: "Intrajornada Queda de internet"}),
        linha("Eq2", "Dani Teste", 2026, 3, 31, {d: "CS" for d in (4, 5, 6)}),
        ["", "", *[P] * 31, "0", "0", "1", "0"],      # linha esvaziada, deve ser ignorada
    ])
    abril = aba(2026, 4, "abril", [
        linha("Eq1", "Ana Teste", 2026, 4, 30, {3: "Feriado"}, preencher_ate=3),
        linha("Eq1", "Caio Teste", 2026, 4, 30, {3: "Feriado"}, preencher_ate=3),   # mudou de equipe
        linha("Eq1", "Eva Teste", 2026, 4, 30, {3: "Feriado"}, preencher_ate=3),    # nova
    ])
    intra = [["Intrajornada Declaração de Horas"], [],
             ["", "Data", "Team Leader", "Assistente", "Tipo de Intrajornada", "Duração (hh:mm)", "Duração (Horas Dec.)", "Observações / Motivo"],
             ["", "09/03/2026", "Eq1", "Ana Teste", "Intrajornada Entrada mais tarde", "1:30", "1,50", "Entrada com atraso justificado"],
             ["", "12/03/2026", "Eq2", "Caio Teste", "Intrajornada Queda de internet", "0:45", "0,75", ""]]
    return {"Março": marco, "Abril": abril, "Intrajornada": intra}


def aplicar(folhas):
    plano = importer.montar_plano(folhas)
    st = Store()
    importer.aplicar_plano(st, plano)
    return plano, st


def test_ocorrencias_minutos_e_justificativa(folhas):
    plano, st = aplicar(folhas)
    occ = st.table("occurrences")
    ass = dict(zip(st.table("assistants").id, st.table("assistants").nome))
    por = {(ass[int(r.assistant_id)], r.tipo): r for r in occ.itertuples()}
    assert por[("Ana Teste", "Atestado")].data == D(2026, 3, 3)
    entrada = por[("Ana Teste", "Entrou mais tarde")]
    assert entrada.minutos == 90 and entrada.justificativa == "Justificada"
    internet = por[("Caio Teste", "Problema com internet")]
    assert internet.minutos == 45 and internet.justificativa == "Neutra"
    decl = por[("Caio Teste", "Declaração de horas")]
    assert decl.minutos == 0 and decl.justificativa == "Justificada" and "preencher" in decl.obs
    assert any("sem minutos" in a for a in plano.avisos)


def test_atestado_em_fim_de_semana_nao_vira_ausencia(folhas):
    plano, st = aplicar(folhas)
    atestados = st.table("occurrences")
    atestados = atestados[atestados.tipo == "Atestado"]
    assert list(atestados.data) == [D(2026, 3, 3)]                  # 7 e 8/mar (sáb/dom) ficaram de fora
    assert any("Atestado: 2" in a for a in plano.avisos)


def test_ferias_viram_um_periodo_unico_atravessando_o_fim_de_semana(folhas):
    plano, st = aplicar(folhas)
    v = st.table("vacations")
    assert len(v) == 1 and (v.iloc[0].data_inicio, v.iloc[0].data_fim) == (D(2026, 3, 16), D(2026, 3, 23))


def test_contratos_entrada_saida_e_desligamento(folhas):
    plano, st = aplicar(folhas)
    a = st.table("assistants").set_index("nome")
    assert a.loc["Bia Teste"].data_saida == D(2026, 3, 24) and a.loc["Bia Teste"].ativo == 0   # 'Desligamento' a partir de 25/03
    assert a.loc["Dani Teste"].data_saida == D(2026, 3, 31)                                    # sumiu em abril
    assert a.loc["Eva Teste"].data_entrada == D(2026, 4, 1)                                    # só apareceu em abril
    assert a.loc["Ana Teste"].data_entrada is None                                              # já existia na 1ª aba
    assert any("Dani Teste" in w for w in plano.avisos)


def test_troca_de_equipe_guarda_historico(folhas):
    _, st = aplicar(folhas)
    cal = calc.Calendar(st.table("assistants"), st.table("assistant_teams"), st.table("exceptions"), st.table("vacations"))
    equipes = dict(zip(st.table("teams").nome, st.table("teams").id))
    caio = int(st.table("assistants").set_index("nome").loc["Caio Teste"].id)
    assert cal.team_on(caio, D(2026, 3, 20)) == equipes["Eq2"]
    assert cal.team_on(caio, D(2026, 4, 1)) == equipes["Eq1"]


def test_cs_vira_folga_individual_e_linha_vazia_e_ignorada(folhas):
    plano, st = aplicar(folhas)
    e = st.table("exceptions")
    cs = e[e.nome.str.startswith("CS")]
    assert len(cs) == 1 and (cs.iloc[0].data_inicio, cs.iloc[0].data_fim) == (D(2026, 3, 4), D(2026, 3, 6))
    assert len(st.table("assistants")) == 5                      # a linha sem nome não virou pessoa
    assert any("sem equipe e sem nome" in a for a in plano.avisos)


def test_dias_revisados_so_quando_equipe_inteira_preenchida(folhas):
    _, st = aplicar(folhas)
    eq = dict(zip(st.table("teams").id, st.table("teams").nome))
    rev = st.table("reviewed_days")
    abril = sorted((eq[int(r.team_id)], r.data) for r in rev.itertuples() if r.data.month == 4)
    assert abril == [("Eq1", D(2026, 4, 1)), ("Eq1", D(2026, 4, 2))]       # 03/04 é feriado; o resto estava em branco
    marco_eq1 = [r.data for r in rev.itertuples() if r.data.month == 3 and eq[int(r.team_id)] == "Eq1"]
    assert len(marco_eq1) == 22                                            # todos os dias úteis de março


def test_importar_duas_vezes_e_bloqueado(folhas):
    plano, st = aplicar(folhas)
    with pytest.raises(ValueError, match="só pode ser feita uma vez"):
        importer.aplicar_plano(st, plano)


def test_feriados_padrao_sao_semeados_para_os_anos_importados(folhas):
    _, st = aplicar(folhas)
    e = st.table("exceptions")
    nomes = set(e[e.tipo == "Feriado"].nome)
    assert {"Sexta-feira Santa", "Tiradentes", "Natal"} <= nomes
    assert {2026, 2027} == {r.data_inicio.year for r in e[e.tipo == "Feriado"].itertuples()}


def test_xlsx_e_texto_geram_o_mesmo_plano(folhas, tmp_path):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nome, linhas in folhas.items():
        ws = wb.create_sheet(nome)
        for r in linhas:
            ws.append(r)
    caminho = tmp_path / "planilha.xlsx"
    wb.save(caminho)
    do_xlsx = importer.montar_plano(importer.ler_xlsx(str(caminho)))
    do_texto = importer.montar_plano(folhas)
    assert do_xlsx.resumo == do_texto.resumo
    assert [(o["chave"], o["data"], o["tipo"], o["minutos"]) for o in do_xlsx.ocorrencias] == \
           [(o["chave"], o["data"], o["tipo"], o["minutos"]) for o in do_texto.ocorrencias]


def test_formato_inesperado_da_erro_claro():
    with pytest.raises(ValueError, match="abas mensais"):
        importer.montar_plano({"Qualquer": [["a", "b"]]})
