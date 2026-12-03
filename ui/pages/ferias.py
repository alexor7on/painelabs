import streamlit as st

from ui import theme
from ui.common import assistentes_da_equipe, ator_atual, equipes_permitidas, erro_amigavel, get_service, mascara


def render_leitura():
    """Assistentes: só veem quem está de férias e quando. Nenhum dado de ABS passa por aqui."""
    sv = get_service()
    st.title("Férias da equipe")
    st.caption("Calendário de consulta. Apenas as team leaders podem alterar.")
    v, a = sv.store.table("vacations"), sv.store.table("assistants")
    nomes = dict(zip(a.id, a.nome))
    v = v[v.data_fim >= sv.hoje()].sort_values("data_inicio")
    if v.empty:
        st.markdown('<div class="abs-vazio">Nenhuma férias programada.</div>', unsafe_allow_html=True)
        return
    st.dataframe([{"Assistente": nomes[int(r.assistant_id)], "Início": r.data_inicio, "Fim": r.data_fim} for r in v.itertuples()],
                 hide_index=True)


def render():
    sv, ator = get_service(), ator_atual()
    equipes = equipes_permitidas(sv, ator)
    st.title("Férias")
    if not equipes:
        st.info("Você ainda não está vinculada a uma equipe.")
        return
    st.caption("Lance o período uma vez. Os dias de férias saem automaticamente dos dias previstos de trabalho. "
               "A visão em calendário chega na próxima etapa.")
    hoje = sv.hoje()
    cal = sv.calendario()
    c1, c2, c3 = st.columns([1.6, 1, 1])
    team = st.selectbox("Equipe", list(equipes), format_func=lambda i: equipes[i], key="fer_eq") if len(equipes) > 1 else next(iter(equipes))
    pessoas = assistentes_da_equipe(cal, team, hoje)
    if not pessoas:
        st.info("Nenhum assistente ativo nesta equipe.")
        return
    aid = c1.selectbox("Assistente", list(pessoas), format_func=lambda i: pessoas[i], key="fer_ass")
    ini = c2.date_input("Início", value=hoje, format="DD/MM/YYYY", key="fer_ini")
    fim = c3.date_input("Fim", value=hoje, format="DD/MM/YYYY", key="fer_fim")
    if st.button("Lançar férias", type="primary", key="fer_btn"):
        try:
            sv.lancar_ferias(ator, aid, ini, fim)
            st.toast("Férias lançadas", icon="✅")
            st.rerun()
        except Exception as e:
            erro_amigavel(e)

    st.markdown("### Férias lançadas")
    v = sv.store.table("vacations")
    v = v[mascara(v, (cal.team_on(int(a), d) in equipes for a, d in zip(v.assistant_id, v.data_inicio)))].sort_values("data_inicio", ascending=False)
    if v.empty:
        st.markdown('<div class="abs-vazio">Nenhuma férias lançada.</div>', unsafe_allow_html=True)
        return
    st.dataframe([{"Nº": int(r.id), "Assistente": cal.assist[int(r.assistant_id)].nome, "Início": r.data_inicio, "Fim": r.data_fim}
                  for r in v.itertuples()], hide_index=True)
    with st.expander("Excluir férias"):
        rot = {int(r.id): f"#{r.id} · {cal.assist[int(r.assistant_id)].nome} · {r.data_inicio:%d/%m} a {r.data_fim:%d/%m/%Y}" for r in v.itertuples()}
        vid = st.selectbox("Férias", list(rot), format_func=lambda i: rot[i], key="fer_del_id")
        if st.button("Excluir férias", key="fer_del"):
            try:
                sv.excluir_ferias(ator, vid)
                st.rerun()
            except Exception as e:
                erro_amigavel(e)
