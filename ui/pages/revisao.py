import streamlit as st

from abs_core import calc
from ui import theme
from ui.common import ator_atual, equipes_permitidas, erro_amigavel, get_service, meses_disponiveis, nome_mes


def render():
    sv, ator = get_service(), ator_atual()
    equipes = equipes_permitidas(sv, ator)
    st.title("Revisão e fechamento")
    if not equipes:
        st.info("Você ainda não está vinculada a uma equipe.")
        return
    st.caption("Marque o dia como revisado quando todas as ocorrências dele estiverem lançadas. Só dias revisados entram no cálculo do ABS.")
    meses = meses_disponiveis(sv)
    c1, c2 = st.columns(2)
    ano, mes = c1.selectbox("Mês", meses, index=len(meses) - 1, format_func=lambda m: nome_mes(*m), key="rev_mes")
    team = c2.selectbox("Equipe", list(equipes), format_func=lambda i: equipes[i], key="rev_eq") if len(equipes) > 1 else next(iter(equipes))
    ini, fim = calc.limites_mes(ano, mes)
    hoje = sv.hoje()
    cal, rev, occ = sv.calendario(), sv.store.table("reviewed_days"), sv.store.table("occurrences")
    feitos = {d for t, d in zip(rev.team_id, rev.data) if int(t) == team}
    dias = cal.team_workdays(team, ini, min(fim, hoje))
    if not dias:
        st.markdown('<div class="abs-vazio">Ainda não há dias úteis neste mês.</div>', unsafe_allow_html=True)
        return
    contagem = {}
    for r in occ.itertuples():
        if ini <= r.data <= fim and cal.team_on(int(r.assistant_id), r.data) == team:
            contagem[r.data] = contagem.get(r.data, 0) + 1
    pend = [d for d in dias if d not in feitos]
    st.markdown(theme.chip(f"{len(dias) - len(pend)} de {len(dias)} dias revisados", "ok" if not pend else "warn"), unsafe_allow_html=True)

    st.dataframe([{"Data": d, "Situação": "Revisado" if d in feitos else "Pendente", "Ocorrências": contagem.get(d, 0)} for d in dias],
                 hide_index=True)

    if pend:
        escolhidos = st.multiselect("Dias pendentes", pend, format_func=lambda d: d.strftime("%a %d/%m").capitalize(), key="rev_sel")
        b1, b2 = st.columns(2)
        if b1.button("Marcar selecionados como revisados", key="rev_ok", disabled=not escolhidos):
            try:
                for d in escolhidos:
                    sv.revisar_dias(ator, team, d)
                st.toast("Dias revisados", icon="✅")
                st.rerun()
            except Exception as e:
                erro_amigavel(e)
        if b2.button(f"Marcar os {len(pend)} pendentes como revisados", type="primary", key="rev_todos"):
            try:
                sv.revisar_dias(ator, team, pend[0], pend[-1])
                st.toast("Dias revisados", icon="✅")
                st.rerun()
            except Exception as e:
                erro_amigavel(e)
    revisados = sorted(feitos & set(dias))
    if revisados:
        with st.expander("Reabrir um dia revisado"):
            d = st.selectbox("Dia", revisados, format_func=lambda x: x.strftime("%d/%m/%Y"), key="rev_reabrir_dia")
            if st.button("Reabrir dia", key="rev_reabrir"):
                try:
                    sv.reabrir_dia(ator, team, d)
                    st.rerun()
                except Exception as e:
                    erro_amigavel(e)

    st.markdown("### Fechamento do mês")
    c = sv.store.table("month_closings")
    fechado = c[(c.team_id == team) & (c.ano == ano) & (c.mes == mes)]
    if len(fechado):
        f = fechado.iloc[0]
        st.markdown(theme.chip(f"Fechado por {f.fechado_por} em {f.fechado_em[:10]}", "ok"), unsafe_allow_html=True)
        st.caption("O mês continua editável. Alterações feitas depois do fechamento ficam marcadas no histórico.")
        if st.button("Reabrir o mês", key="rev_reabrir_mes"):
            try:
                sv.reabrir_mes(ator, team, ano, mes)
                st.rerun()
            except Exception as e:
                erro_amigavel(e)
    else:
        if pend:
            st.warning(f"Ainda há {len(pend)} dia(s) sem revisão. Você pode fechar mesmo assim e revisar depois.")
        if st.button("Fechar o mês", key="rev_fechar"):
            try:
                sv.fechar_mes(ator, team, ano, mes)
                st.toast("Mês fechado", icon="🔒")
                st.rerun()
            except Exception as e:
                erro_amigavel(e)
