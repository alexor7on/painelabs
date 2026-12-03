import io

import pandas as pd
import streamlit as st

from abs_core import importer
from abs_core.config import PAPEIS
from ui.auth import ROTULO_PAPEL
from ui.common import ator_atual, erro_amigavel, get_service, seguro_excel


def _usuarios(sv, ator):
    u = sv.store.table("users")
    nomes_eq = {int(r.id): r.nome for r in sv.store.table("teams").itertuples()}
    st.dataframe([{"E-mail": r.email, "Nome": r.nome, "Perfil": ROTULO_PAPEL[r.papel],
                   "Equipe": "—" if pd.isna(r.team_id) else nomes_eq.get(int(r.team_id), "—"),
                   "Situação": "Ativo" if r.ativo == 1 else "Inativo"} for r in u.itertuples()], hide_index=True)
    st.markdown("### Incluir ou alterar acesso")
    c1, c2 = st.columns(2)
    email = c1.text_input("E-mail corporativo", max_chars=120, key="adm_u_email")
    nome = c2.text_input("Nome", max_chars=120, key="adm_u_nome")
    papeis = [p for p in PAPEIS if p != "assistente"]
    d1, d2 = st.columns(2)
    papel = d1.selectbox("Perfil", papeis, format_func=lambda p: ROTULO_PAPEL[p], key="adm_u_papel")
    team = d2.selectbox("Equipe", list(nomes_eq), format_func=lambda i: nomes_eq[i], key="adm_u_eq") if papel == "tl" and nomes_eq else None
    st.caption("Assistentes não precisam de acesso liberado aqui: basta cadastrá-los em Pessoas, com o e-mail corporativo.")
    if st.button("Salvar acesso", type="primary", key="adm_u_btn"):
        try:
            sv.salvar_usuario(ator, email, nome, papel, team)
            st.toast("Acesso salvo", icon="✅")
            st.rerun()
        except Exception as e:
            erro_amigavel(e)
    if len(u):
        with st.expander("Desativar ou reativar um acesso"):
            alvo = st.selectbox("Usuário", list(u.email), key="adm_u_alvo")
            c3, c4 = st.columns(2)
            if c3.button("Desativar", key="adm_u_off"):
                try:
                    sv.definir_usuario_ativo(ator, alvo, False)
                    st.rerun()
                except Exception as e:
                    erro_amigavel(e)
            if c4.button("Reativar", key="adm_u_on"):
                try:
                    sv.definir_usuario_ativo(ator, alvo, True)
                    st.rerun()
                except Exception as e:
                    erro_amigavel(e)


def _parametros(sv, ator):
    st.markdown("### Jornada diária")
    st.caption("Usada para converter minutos de intrajornada em fração de dia. 08h às 17h = 540 minutos.")
    minutos = st.number_input("Minutos por dia", min_value=60, max_value=720, value=sv.jornada, step=10, key="adm_jornada")
    if st.button("Salvar jornada", key="adm_jornada_btn"):
        try:
            sv.definir_jornada(ator, int(minutos))
            st.toast("Jornada salva. Os números foram recalculados.", icon="✅")
        except Exception as e:
            erro_amigavel(e)


def _importar(sv, ator):
    st.markdown("### Importar histórico da planilha")
    if len(sv.store.table("assistants")):
        st.info("O histórico já foi importado. A importação inicial só pode ser feita uma vez, para não duplicar registros.")
        return
    st.caption("Envie o arquivo .xlsx baixado do Google Sheets (Arquivo > Fazer download > Microsoft Excel).")
    arq = st.file_uploader("Planilha de controle de ABS", type=["xlsx"], key="adm_up")
    if arq is None:
        return
    try:
        plano = importer.montar_plano(importer.ler_xlsx(io.BytesIO(arq.getvalue())))
    except Exception as e:
        st.error(f"Não consegui ler a planilha: {e}")
        return
    r = plano.resumo
    st.success(f"Pronto para importar: {r['assistentes']} assistentes, {r['equipes']} equipes, {r['ocorrencias']} ocorrências, "
               f"{r['periodos_ferias']} períodos de férias e {r['dias_revisados']} dias revisados ({', '.join(r['meses'])}).")
    if plano.avisos:
        with st.expander(f"{len(plano.avisos)} aviso(s) para conferir antes de importar", expanded=True):
            for a in plano.avisos:
                st.write("• " + a)
    if st.button("Importar histórico", type="primary", key="adm_imp"):
        try:
            importer.aplicar_plano(sv.store, plano, por=ator.email)
            st.toast("Histórico importado", icon="✅")
            st.rerun()
        except Exception as e:
            st.error(str(e) if isinstance(e, ValueError) else "Não foi possível importar. Nada foi gravado.")


def _exportar(sv, ator):
    st.markdown("### Exportar para Excel")
    st.caption("Cópia de segurança em planilha: ocorrências, assistentes, férias e exceções.")
    cal = sv.calendario()
    occ = sv.store.table("occurrences")
    teams = {int(r.id): r.nome for r in sv.store.table("teams").itertuples()}
    a = sv.store.table("assistants")
    nomes = dict(zip(a.id, a.nome))
    ocorrencias = pd.DataFrame([{
        "Data": r.data, "Assistente": nomes[int(r.assistant_id)], "Equipe": teams.get(cal.team_on(int(r.assistant_id), r.data), ""),
        "Tipo": r.tipo, "Minutos": r.minutos, "Classificação": r.justificativa, "Observação": r.obs, "Lançado por": r.criado_por}
        for r in occ.itertuples()])
    assistentes = a.assign(Equipe=[teams.get(cal.team_on(int(i), sv.hoje()), "") for i in a.id])[
        ["nome", "email", "tipo", "Equipe", "data_entrada", "data_saida", "ativo"]]
    v = sv.store.table("vacations")
    ferias = pd.DataFrame([{"Assistente": nomes[int(r.assistant_id)], "Início": r.data_inicio, "Fim": r.data_fim} for r in v.itertuples()])
    exc = sv.store.table("exceptions")[["tipo", "nome", "data_inicio", "data_fim", "escopo"]]
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        for nome, df in (("Ocorrências", ocorrencias), ("Assistentes", assistentes), ("Férias", ferias), ("Exceções", exc)):
            df.map(seguro_excel).to_excel(w, sheet_name=nome, index=False)
    st.download_button("Baixar Excel", data=buf.getvalue(), file_name=f"abs_{sv.hoje():%Y-%m-%d}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="adm_exp")


def _pendencias(sv):
    st.markdown("### Pendências de cadastro")
    p = sv.pendencias()
    st.write(f"**Temporários sem data de fim:** {', '.join(p['temporarios_sem_fim']) or 'nenhum'}")
    st.write(f"**Assistentes sem e-mail:** {len(p['sem_email'])}")
    st.write(f"**Ocorrências de intrajornada sem minutos:** {len(p['ocorrencias_sem_minutos'])}")
    if p["ocorrencias_em_dia_sem_trabalho"]:
        st.write("**Ocorrências em dia que não é de trabalho** (não entram na conta; corrija ou exclua):")
        st.dataframe([{"Nº": x["id"], "Assistente": x["assistente"], "Data": x["data"], "Tipo": x["tipo"], "Motivo": x["motivo"]}
                      for x in p["ocorrencias_em_dia_sem_trabalho"]], hide_index=True)


def render():
    sv, ator = get_service(), ator_atual()
    st.title("Administração")
    abas = st.tabs(["Acessos", "Parâmetros", "Importar planilha", "Exportar", "Pendências"])
    with abas[0]:
        _usuarios(sv, ator)
    with abas[1]:
        _parametros(sv, ator)
    with abas[2]:
        _importar(sv, ator)
    with abas[3]:
        _exportar(sv, ator)
    with abas[4]:
        _pendencias(sv)
