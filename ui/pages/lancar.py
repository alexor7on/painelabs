import datetime as dt

import streamlit as st

from abs_core.config import JUST_J, TIPOS
from ui import theme
from ui.common import (EMOJI_JUST, ator_atual, assistentes_da_equipe, equipes_permitidas, erro_amigavel, get_service, mascara,
                       meses_disponiveis, nome_mes)
from abs_core import calc


def render():
    sv, ator = get_service(), ator_atual()
    equipes = equipes_permitidas(sv, ator)
    st.title("Lançamentos")
    if not equipes:
        st.info("Você ainda não está vinculada a uma equipe.")
        return
    hoje = sv.hoje()
    st.markdown("### Lançar ocorrência")
    c1, c2, c3 = st.columns([1.2, 1.4, 2])
    data = c1.date_input("Data", value=hoje, max_value=hoje, format="DD/MM/YYYY", key="lan_data")
    team = c2.selectbox("Equipe", list(equipes), format_func=lambda i: equipes[i], key="lan_eq") if len(equipes) > 1 else next(iter(equipes))
    cal = sv.calendario()
    pessoas = assistentes_da_equipe(cal, team, data)
    if not pessoas:
        st.info("Nenhum assistente desta equipe com contrato vigente nesta data.")
        return
    aid = c3.selectbox("Assistente", list(pessoas), format_func=lambda i: pessoas[i], key="lan_ass")
    motivo = cal.off_reason(aid, data)
    if motivo:
        st.warning(f"{pessoas[aid]} não trabalha em {data:%d/%m/%Y} ({motivo}). Escolha outra data.")

    d1, d2 = st.columns([1.6, 1])
    tipo = d1.selectbox("Tipo", list(TIPOS), key="lan_tipo")
    cfg = TIPOS[tipo]
    minutos, justificada = None, None
    if cfg["kind"] == "min":
        minutos = d2.number_input("Minutos", min_value=1, max_value=sv.jornada, value=30, step=5, key="lan_min")
    if cfg["just"] is None:
        r = st.radio("Foi justificado?", ["Sim", "Não"], index=None, horizontal=True, key="lan_just")
        justificada = None if r is None else (r == "Sim")
    else:
        st.caption(f"Será registrado como {EMOJI_JUST[cfg['just']].split(' ', 1)[1].lower()}.")
    obs = st.text_input("Observação (opcional)", max_chars=300, key="lan_obs")
    if st.button("Lançar ocorrência", type="primary", key="lan_btn", disabled=bool(motivo)):
        try:
            sv.lancar_ocorrencia(ator, aid, data, tipo, minutos, justificada, obs)
            st.toast(f"{tipo} lançado para {pessoas[aid]}", icon="✅")
        except Exception as e:
            erro_amigavel(e)

    st.markdown("### Ocorrências do mês")
    meses = meses_disponiveis(sv)
    ano, mes = st.selectbox("Mês", meses, index=len(meses) - 1, format_func=lambda m: nome_mes(*m), key="lan_mes")
    ini, fim = calc.limites_mes(ano, mes)
    occ = sv.store.table("occurrences")
    occ = occ[(occ.data >= ini) & (occ.data <= fim)]
    occ = occ[mascara(occ, (cal.team_on(int(a), d) in equipes for a, d in zip(occ.assistant_id, occ.data)))]
    if len(equipes) > 1:
        eq = st.selectbox("Filtrar equipe", [None, *equipes], format_func=lambda i: "Todas" if i is None else equipes[i], key="lan_filtro")
        if eq is not None:
            occ = occ[mascara(occ, (cal.team_on(int(a), d) == eq for a, d in zip(occ.assistant_id, occ.data)))]
    if occ.empty:
        st.markdown('<div class="abs-vazio">Nenhuma ocorrência neste mês.</div>', unsafe_allow_html=True)
        return
    occ = occ.sort_values(["data", "id"], ascending=[False, False])
    tabela = occ.assign(Assistente=occ.assistant_id.map(lambda a: cal.assist[int(a)].nome),
                        Classificação=occ.justificativa.map(EMOJI_JUST))
    st.dataframe(tabela[["id", "data", "Assistente", "tipo", "minutos", "Classificação", "obs", "criado_por"]]
                 .rename(columns={"id": "Nº", "data": "Data", "tipo": "Tipo", "minutos": "Minutos",
                                  "obs": "Observação", "criado_por": "Lançado por"}), hide_index=True)

    with st.expander("Corrigir ou excluir uma ocorrência"):
        rotulos = {int(r.id): f"#{r.id} · {r.data:%d/%m} · {cal.assist[int(r.assistant_id)].nome} · {r.tipo}" for r in occ.itertuples()}
        oid = st.selectbox("Ocorrência", list(rotulos), format_func=lambda i: rotulos[i], key="lan_edit_id")
        atual = occ[occ.id == oid].iloc[0]
        cfg2 = TIPOS[atual.tipo]
        e1, e2 = st.columns(2)
        novos_min = e1.number_input("Minutos", min_value=1, max_value=sv.jornada, value=int(atual.minutos or 30), step=5, key=f"edit_min_{oid}") if cfg2["kind"] == "min" else None
        nova_just = None
        if cfg2["just"] is None:
            r = e2.radio("Foi justificado?", ["Sim", "Não"], index=0 if atual.justificativa == JUST_J else 1, horizontal=True, key=f"edit_just_{oid}")
            nova_just = r == "Sim"
        nova_obs = st.text_input("Observação", value=atual.obs or "", max_chars=300, key=f"edit_obs_{oid}")
        b1, b2 = st.columns(2)
        if b1.button("Salvar correção", key="edit_salvar"):
            try:
                sv.editar_ocorrencia(ator, oid, novos_min, nova_just, nova_obs)
                st.toast("Correção salva", icon="✅")
            except Exception as e:
                erro_amigavel(e)
        if b2.button("Excluir ocorrência", key="edit_excluir"):
            try:
                sv.excluir_ocorrencia(ator, oid)
                st.toast("Ocorrência excluída", icon="🗑️")
                st.rerun()
            except Exception as e:
                erro_amigavel(e)
