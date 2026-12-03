import plotly.graph_objects as go
import streamlit as st

from abs_core import calc
from ui import theme
from ui.common import (EMOJI_JUST, ator_atual, equipes_permitidas, get_service, mascara, meses_ate, meses_disponiveis,
                       nome_mes)

RECORTES = ("Geral", "Fixos", "Temporários")


def _base(sv, cal, occ, rev, ano, mes, ids, provisorio):
    ini, fim = calc.limites_mes(ano, mes)
    base, ign = calc.montar_base(cal, occ, rev, ini, fim, sv.jornada, somente_revisados=not provisorio, hoje=sv.hoje())
    ign = ign[mascara(ign, (cal.team_on(int(a), d) in ids for a, d in zip(ign.assistant_id, ign.data)))]  # só as equipes permitidas
    return base[base.team_id.isin(ids)], ign


def _linhas(df, nomes_equipe=None):
    out = []
    for r in df.itertuples():
        out.append({"nome": r.nome, "sub": getattr(r, "sub", ""), "previstos": r.previstos, "dias": r.dias_abs,
                    "minutos": r.minutos, "total": r.abs_total_pct, "verde": r.verde_pct,
                    "amarelo": r.amarelo_pct, "vermelho": r.vermelho_pct})
    return out


def _tendencia(sv, cal, occ, rev, ano, mes, ids, provisorio, recorte):
    rotulos, cols = [], {"verde_pct": [], "amarelo_pct": [], "vermelho_pct": []}
    for a, m in meses_ate(sv, ano, mes, 6):
        b, _ = _base(sv, cal, occ, rev, a, m, ids, provisorio)
        t = calc.agregar(b, None, recorte).iloc[0]
        rotulos.append(f"{a}-{m:02d}")
        for k in cols:
            cols[k].append(None if t.previstos == 0 else float(t[k]) * 100)
    fig = go.Figure()
    for (nome, cor), k in zip(theme.CORES, cols):
        fig.add_bar(x=rotulos, y=cols[k], name=nome, marker_color=cor,
                    hovertemplate=nome + ": %{y:.2f}%<extra></extra>")
    fig.update_layout(barmode="stack", height=300, margin=dict(l=0, r=0, t=10, b=0),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      legend=dict(orientation="h", y=1.12, x=0), yaxis=dict(ticksuffix="%", gridcolor="#E3E7EE"),
                      font=dict(family="IBM Plex Sans, sans-serif", color="#172033"))
    return fig


def _recorte(sv, cal, occ, rev, base, recorte, ids, ano, mes, equipes, provisorio, ator):
    tot = calc.agregar(base, None, recorte).iloc[0]
    if tot.previstos == 0:
        st.markdown('<div class="abs-vazio">Ainda não há dias revisados neste recorte. '
                    'Marque os dias como revisados em <b>Revisão e fechamento</b> para ver os números.</div>', unsafe_allow_html=True)
        return
    nota = (f"{theme.num(tot.dias_abs)} dia(s) de ausência e {tot.minutos:.0f} min de intrajornada "
            f"em {tot.previstos:.0f} dias previstos")
    st.markdown(theme.kpi(f"ABS total em {nome_mes(ano, mes)}", tot.abs_total_pct, nota,
                          tot.verde_pct, tot.amarelo_pct, tot.vermelho_pct,
                          [("Ausências em dias", theme.pct(tot.abs_dias_pct)),
                           ("Intrajornada", f"{theme.pct(tot.intra_pct)}  ·  {tot.minutos:.0f} min"),
                           ("Dias previstos", f"{tot.previstos:.0f}")]), unsafe_allow_html=True)

    if len(ids) > 1:
        st.markdown("### Por equipe")
        eq = calc.agregar(base, ["team_id"], recorte)
        eq["nome"] = eq.team_id.map(lambda i: equipes.get(int(i), "—"))
        eq = eq.sort_values("abs_total_pct", ascending=False)
        escala = max(eq.abs_total_pct.max(), 0.0001)
        st.markdown(theme.tabela_ranking(_linhas(eq), "Equipe", escala), unsafe_allow_html=True)

    st.markdown("### Por assistente")
    por = calc.agregar(base, ["assistant_id", "nome"], recorte)
    ult = base.sort_values("previstos").groupby("assistant_id").team_id.last()
    por["sub"] = [f"{equipes.get(int(ult[a]), '')} · {c}" for a, c in
                  zip(por.assistant_id, por.assistant_id.map(lambda a: cal.assist[int(a)].tipo))]
    por = por.sort_values(["abs_total_pct", "nome"], ascending=[False, True])
    escala = max(por.abs_total_pct.max(), 0.0001)
    st.markdown(theme.tabela_ranking(_linhas(por), "Assistente", escala), unsafe_allow_html=True)

    st.markdown("### Evolução nos últimos 6 meses")
    st.plotly_chart(_tendencia(sv, cal, occ, rev, ano, mes, ids, provisorio, recorte), key=f"tend_{recorte}")

    st.markdown("### Detalhe de um assistente")
    nomes = dict(zip(por.assistant_id.astype(int), por.nome))
    if nomes:
        aid = st.selectbox("Assistente", list(nomes), format_func=lambda i: nomes[i], key=f"det_{recorte}")
        ini, fim = calc.limites_mes(ano, mes)
        o = occ[(occ.assistant_id == aid) & (occ.data >= ini) & (occ.data <= fim)].sort_values("data")
        if o.empty:
            st.caption("Nenhuma ocorrência neste mês.")
        else:
            st.dataframe(o.assign(data=o.data, justificativa=o.justificativa.map(EMOJI_JUST))
                         [["data", "tipo", "minutos", "justificativa", "obs"]]
                         .rename(columns={"data": "Data", "tipo": "Tipo", "minutos": "Minutos",
                                          "justificativa": "Classificação", "obs": "Observação"}),
                         hide_index=True)


def render():
    sv, ator = get_service(), ator_atual()
    equipes = equipes_permitidas(sv, ator)
    st.title("Painel de ABS")
    if not equipes:
        st.info("Você ainda não está vinculada a uma equipe. Peça à coordenação para ajustar o seu acesso.")
        return
    meses = meses_disponiveis(sv)
    c1, c2, c3 = st.columns([2, 2, 3])
    ano, mes = c1.selectbox("Mês", meses, index=len(meses) - 1, format_func=lambda m: nome_mes(*m), key="painel_mes")
    if len(equipes) > 1:
        filtro = c2.selectbox("Equipe", [None, *equipes], format_func=lambda i: "Todas as equipes" if i is None else equipes[i], key="painel_eq")
    else:
        filtro = next(iter(equipes))
        c2.selectbox("Equipe", [filtro], format_func=lambda i: equipes[i], disabled=True, key="painel_eq1")
    provisorio = c3.toggle("Incluir dias ainda não revisados (provisório)", key="painel_prov",
                           help="Por padrão só entram na conta os dias que a líder marcou como revisados.")
    ids = [filtro] if filtro is not None else list(equipes)

    cal, occ, rev = sv.calendario(), sv.store.table("occurrences"), sv.store.table("reviewed_days")
    ini, fim = calc.limites_mes(ano, mes)
    for tid in ids:
        pend = calc.dias_pendentes(cal, rev, tid, ini, fim, sv.hoje())
        if pend and not provisorio:
            ate = ", ".join(d.strftime("%d/%m") for d in pend[:6]) + ("…" if len(pend) > 6 else "")
            st.warning(f"{equipes[tid]}: {len(pend)} dia(s) sem revisão ({ate}). Esses dias ainda não entram na conta.")

    base, ign = _base(sv, cal, occ, rev, ano, mes, ids, provisorio)
    abas = st.tabs(list(RECORTES))
    for aba, recorte in zip(abas, RECORTES):
        with aba:
            _recorte(sv, cal, occ, rev, base, recorte, ids, ano, mes, equipes, provisorio, ator)
    if len(ign):
        with st.expander(f"{len(ign)} ocorrência(s) fora da conta"):
            nomes = {a: x.nome for a, x in cal.assist.items()}
            st.dataframe(ign.assign(assistente=ign.assistant_id.map(nomes))[["data", "assistente", "tipo", "motivo"]]
                         .rename(columns={"data": "Data", "assistente": "Assistente", "tipo": "Tipo", "motivo": "Motivo"}),
                         hide_index=True)
