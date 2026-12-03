import datetime as dt

import streamlit as st

from abs_core.config import CONTRATOS
from ui import theme
from ui.common import ator_atual, equipes_permitidas, erro_amigavel, get_service


def render():
    sv, ator = get_service(), ator_atual()
    equipes = equipes_permitidas(sv, ator)
    st.title("Pessoas")
    if not equipes:
        st.info("Você ainda não está vinculada a uma equipe.")
        return
    hoje = sv.hoje()
    cal = sv.calendario()

    todos = sv.store.table("assistants")
    sem_fim = [r.nome for r in todos.itertuples()
               if r.ativo == 1 and r.tipo == "Temporário" and r.data_saida is None and cal.team_on(int(r.id), hoje) in equipes]
    if sem_fim:
        st.warning(f"{len(sem_fim)} temporário(s) sem data de fim de contrato: {', '.join(sem_fim[:5])}{'…' if len(sem_fim) > 5 else ''}. "
                   "Informe a data para o cálculo dos dias previstos ficar correto.")

    st.markdown("### Cadastrar assistente")
    c1, c2 = st.columns(2)
    nome = c1.text_input("Nome completo", max_chars=120, key="pes_nome")
    email = c2.text_input("E-mail corporativo", max_chars=120, key="pes_email")
    d1, d2, d3 = st.columns(3)
    team = d1.selectbox("Equipe", list(equipes), format_func=lambda i: equipes[i], key="pes_eq") if len(equipes) > 1 else next(iter(equipes))
    temporario = d2.selectbox("É temporário?", ["Não", "Sim"], key="pes_temp") == "Sim"
    entrada = d3.date_input("Data de entrada", value=hoje, format="DD/MM/YYYY", key="pes_entrada")
    informar_fim = st.checkbox("Informar a data de fim do contrato agora", value=False, key="pes_fim_chk")
    saida = st.date_input("Data de fim do contrato", value=entrada, min_value=entrada, format="DD/MM/YYYY", key="pes_fim") if informar_fim else None
    if st.button("Cadastrar", type="primary", key="pes_btn"):
        try:
            sv.cadastrar_assistente(ator, nome, email, team, temporario, entrada, saida)
            st.toast("Assistente cadastrado", icon="✅")
            st.rerun()
        except Exception as e:
            erro_amigavel(e)

    st.markdown("### Assistentes")
    a = sv.store.table("assistants")
    linhas = []
    for r in a.itertuples():
        tid = cal.team_on(int(r.id), hoje)
        if tid not in equipes:
            continue
        linhas.append({"Nº": int(r.id), "Nome": r.nome, "Equipe": equipes[tid], "Contrato": r.tipo, "Entrada": r.data_entrada,
                       "Saída": r.data_saida, "E-mail": r.email or "—", "Situação": "Ativo" if r.ativo == 1 else "Desligado"})
    st.dataframe(linhas, hide_index=True)
    if not linhas:
        return
    nomes = {l["Nº"]: l["Nome"] for l in linhas}
    with st.expander("Definir data de saída do contrato"):
        aid = st.selectbox("Assistente", list(nomes), format_func=lambda i: nomes[i], key="pes_sai_ass")
        dsaida = st.date_input("Último dia de trabalho", value=hoje, format="DD/MM/YYYY", key="pes_sai_data")
        if st.button("Salvar data de saída", key="pes_sai_btn"):
            try:
                sv.definir_saida(ator, aid, dsaida)
                st.toast("Data de saída salva", icon="✅")
                st.rerun()
            except Exception as e:
                erro_amigavel(e)
    if ator.global_:
        with st.expander("Transferir de equipe"):
            aid2 = st.selectbox("Assistente", list(nomes), format_func=lambda i: nomes[i], key="pes_tr_ass")
            nova = st.selectbox("Nova equipe", list(equipes), format_func=lambda i: equipes[i], key="pes_tr_eq")
            desde = st.date_input("A partir de", value=hoje, format="DD/MM/YYYY", key="pes_tr_data")
            st.caption("Os dias anteriores continuam contando na equipe antiga.")
            if st.button("Transferir", key="pes_tr_btn"):
                try:
                    sv.transferir_assistente(ator, aid2, nova, desde)
                    st.toast("Transferência registrada", icon="✅")
                    st.rerun()
                except Exception as e:
                    erro_amigavel(e)
