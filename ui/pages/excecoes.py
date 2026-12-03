import streamlit as st

from abs_core.config import ESCOPOS
from ui.common import ator_atual, equipes_permitidas, erro_amigavel, get_service, mascara


def _tabela(df, cal, equipes):
    out = []
    for r in df.itertuples():
        alvo = "Toda a operação"
        if r.escopo == "Equipe":
            alvo = equipes.get(int(r.team_id), "Equipe")
        elif r.escopo == "Assistente" and int(r.assistant_id) in cal.assist:
            alvo = cal.assist[int(r.assistant_id)].nome
        out.append({"Nº": int(r.id), "Descrição": r.nome, "Tipo": r.tipo, "Início": r.data_inicio, "Fim": r.data_fim, "Abrangência": alvo})
    return out


def render():
    sv, ator = get_service(), ator_atual()
    equipes = equipes_permitidas(sv, ator)
    st.title("Feriados e recessos")
    st.caption("Dias aqui não contam como dia de trabalho e saem do cálculo do ABS.")
    hoje, cal = sv.hoje(), sv.calendario()
    e = sv.store.table("exceptions")
    aba_fer, aba_rec = st.tabs(["Feriados", "Recessos e folgas"])

    with aba_fer:
        ano = st.selectbox("Ano", [hoje.year - 1, hoje.year, hoje.year + 1], index=1, key="exc_ano")
        f = e[(e.tipo == "Feriado") & e.data_inicio.map(lambda d: d.year == ano)].sort_values("data_inicio")
        st.dataframe(_tabela(f, cal, equipes), hide_index=True)
        if ator.global_:
            c1, c2, c3 = st.columns([1, 2, 1])
            d = c1.date_input("Data", value=hoje, format="DD/MM/YYYY", key="exc_fer_data")
            n = c2.text_input("Nome do feriado", max_chars=120, key="exc_fer_nome")
            c3.write("")
            if c3.button("Incluir feriado", key="exc_fer_add"):
                try:
                    sv.adicionar_excecao(ator, "Feriado", d, d, "Todos", n)
                    st.rerun()
                except Exception as ex:
                    erro_amigavel(ex)
            if len(f):
                rot = {int(r.id): f"{r.data_inicio:%d/%m} · {r.nome}" for r in f.itertuples()}
                rid = st.selectbox("Remover feriado", list(rot), format_func=lambda i: rot[i], key="exc_fer_del_id")
                b1, b2 = st.columns(2)
                if b1.button("Remover", key="exc_fer_del"):
                    try:
                        sv.remover_excecao(ator, rid)
                        st.rerun()
                    except Exception as ex:
                        erro_amigavel(ex)
                if b2.button(f"Restaurar feriados padrão de {ano}", key="exc_fer_rest"):
                    try:
                        n_rest = sv.restaurar_feriados(ator, ano)
                        st.toast(f"{n_rest} feriado(s) restaurado(s)", icon="✅")
                        st.rerun()
                    except Exception as ex:
                        erro_amigavel(ex)
        else:
            st.caption("Só a coordenação e a líder geral alteram feriados.")

    with aba_rec:
        r_df = e[e.tipo != "Feriado"].sort_values("data_inicio", ascending=False)
        r_df = r_df[mascara(r_df, ((r.escopo == "Todos") or (r.escopo == "Equipe" and int(r.team_id) in equipes) or
                     (r.escopo == "Assistente" and cal.team_on(int(r.assistant_id), r.data_inicio) in equipes) for r in r_df.itertuples()))]
        st.dataframe(_tabela(r_df, cal, equipes), hide_index=True)
        st.markdown("### Incluir recesso ou folga")
        c1, c2 = st.columns(2)
        tipo = c1.selectbox("Tipo", ["Recesso", "Folga"], key="exc_tipo")
        opcoes = [e_ for e_ in ESCOPOS if e_ != "Todos" or ator.global_]
        escopo = c2.selectbox("Abrangência", opcoes, format_func=lambda x: {"Todos": "Toda a operação", "Equipe": "Uma equipe", "Assistente": "Um assistente"}[x], key="exc_escopo")
        d1, d2 = st.columns(2)
        ini = d1.date_input("Início", value=hoje, format="DD/MM/YYYY", key="exc_ini")
        fim = d2.date_input("Fim", value=hoje, format="DD/MM/YYYY", key="exc_fim")
        team = aid = None
        if escopo in ("Equipe", "Assistente"):
            team = st.selectbox("Equipe", list(equipes), format_func=lambda i: equipes[i], key="exc_eq") if len(equipes) > 1 else next(iter(equipes))
        if escopo == "Assistente":
            from ui.common import assistentes_da_equipe
            pessoas = assistentes_da_equipe(cal, team, ini)
            aid = st.selectbox("Assistente", list(pessoas), format_func=lambda i: pessoas[i], key="exc_ass") if pessoas else None
        desc = st.text_input("Descrição", max_chars=120, key="exc_desc", placeholder="Ex.: recesso de fim de ano")
        if st.button("Incluir", type="primary", key="exc_add"):
            try:
                sv.adicionar_excecao(ator, tipo, ini, fim, escopo, desc, team, aid)
                st.toast(f"{tipo} incluído", icon="✅")
                st.rerun()
            except Exception as ex:
                erro_amigavel(ex)
        if len(r_df):
            rot = {int(r.id): f"#{r.id} · {r.nome} · {r.data_inicio:%d/%m} a {r.data_fim:%d/%m/%Y}" for r in r_df.itertuples()}
            with st.expander("Remover recesso ou folga"):
                rid = st.selectbox("Registro", list(rot), format_func=lambda i: rot[i], key="exc_rem_id")
                if st.button("Remover", key="exc_rem"):
                    try:
                        sv.remover_excecao(ator, rid)
                        st.rerun()
                    except Exception as ex:
                        erro_amigavel(ex)
