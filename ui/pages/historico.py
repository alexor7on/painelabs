import pandas as pd
import streamlit as st

from ui.common import ator_atual, equipes_permitidas, get_service


def render():
    sv, ator = get_service(), ator_atual()
    equipes = equipes_permitidas(sv, ator)
    st.title("Histórico de alterações")
    st.caption("Quem mudou o quê e quando. Linhas marcadas foram feitas depois do fechamento do mês.")
    log = sv.store.table("audit_log")
    if not ator.global_:
        log = log[log.team_id.isin(list(equipes))]
    if log.empty:
        st.markdown('<div class="abs-vazio">Nenhuma alteração registrada.</div>', unsafe_allow_html=True)
        return
    so_pos = st.checkbox("Mostrar só alterações depois do fechamento", key="hist_pos")
    if so_pos:
        log = log[log.pos_fechamento == 1]
    log = log.sort_values("id", ascending=False).head(500)
    nomes = {int(r.id): r.nome for r in sv.store.table("teams").itertuples()}
    st.dataframe([{"Quando": r.quando.replace("T", " "), "Quem": r.quem, "Ação": r.acao, "Detalhe": r.detalhe,
                   "Equipe": "—" if pd.isna(r.team_id) else nomes.get(int(r.team_id), "—"),
                   "Depois do fechamento": "Sim" if r.pos_fechamento else ""} for r in log.itertuples()], hide_index=True)
