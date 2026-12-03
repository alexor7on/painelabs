"""Painel de ABS. Para rodar: streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="Painel de ABS", page_icon="📊", layout="wide", initial_sidebar_state="expanded")

from ui import auth, theme  # noqa: E402
from ui.common import get_service  # noqa: E402
from ui.pages import admin, excecoes, ferias, historico, lancar, painel, pessoas, revisao  # noqa: E402


def paginas_do_papel(ator):
    if ator.papel == "assistente":
        return [st.Page(ferias.render_leitura, title="Férias", icon=":material/beach_access:", url_path="ferias")]
    p = [st.Page(painel.render, title="Painel", icon=":material/space_dashboard:", url_path="painel", default=True),
         st.Page(lancar.render, title="Lançamentos", icon=":material/edit_note:", url_path="lancamentos"),
         st.Page(revisao.render, title="Revisão e fechamento", icon=":material/fact_check:", url_path="revisao"),
         st.Page(ferias.render, title="Férias", icon=":material/beach_access:", url_path="ferias"),
         st.Page(pessoas.render, title="Pessoas", icon=":material/group:", url_path="pessoas"),
         st.Page(excecoes.render, title="Feriados e recessos", icon=":material/event_busy:", url_path="excecoes"),
         st.Page(historico.render, title="Histórico", icon=":material/history:", url_path="historico")]
    if ator.papel == "coordenacao":
        p.append(st.Page(admin.render, title="Administração", icon=":material/settings:", url_path="admin"))
    return p


theme.aplicar()
sv = get_service()
ator = auth.identificar(sv)
st.session_state["ator"] = ator
auth.barra_lateral(ator)
st.navigation(paginas_do_papel(ator)).run()
