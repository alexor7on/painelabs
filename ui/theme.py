"""Identidade visual: azul-tinta como base, e o trio verde/amarelo/vermelho reservado só para o significado
(justificado / sem classificação / injustificado). A 'régua' de composição é o elemento de assinatura."""
import html

import streamlit as st

VERDE, AMARELO, VERMELHO = "#2F9E62", "#E7A400", "#D9453B"
CORES = (("Justificado", VERDE), ("Sem classificação", AMARELO), ("Injustificado", VERMELHO))

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&display=swap');
html, body, .stApp, [data-testid="stSidebar"], button, input, textarea, select {
  font-family: 'IBM Plex Sans', system-ui, -apple-system, 'Segoe UI', sans-serif !important;
}
.block-container { padding-top: 2.2rem; max-width: 1180px; }
h1 { font-weight: 700; letter-spacing: -0.02em; font-size: 1.9rem !important; }
h2, h3 { font-weight: 600; letter-spacing: -0.01em; }
.abs-num, .abs-table td, .abs-table th { font-variant-numeric: tabular-nums; }

.abs-kpi { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); background: #fff;
  border: 1px solid #E3E7EE; border-radius: 12px; margin: 0.4rem 0 1.4rem 0; overflow: hidden; }
.abs-kpi-main { padding: 1.4rem 1.6rem 1.3rem 1.6rem; }
.abs-kpi-label { color: #5B6578; font-size: 0.92rem; }
.abs-kpi-value { font-size: 3.6rem; font-weight: 700; letter-spacing: -0.035em; line-height: 1.05; color: #172033; margin: 0.15rem 0 0.2rem 0; }
.abs-kpi-note { color: #5B6578; font-size: 0.9rem; margin-bottom: 1rem; }
.abs-kpi-side { border-left: 1px solid #E3E7EE; display: flex; flex-direction: column; justify-content: center; }
.abs-stat { padding: 0.85rem 1.4rem; border-bottom: 1px solid #E3E7EE; }
.abs-stat:last-child { border-bottom: 0; }
.abs-stat b { display: block; font-size: 1.35rem; font-weight: 600; color: #172033; }
.abs-stat span { color: #5B6578; font-size: 0.86rem; }

.abs-regua { display: flex; gap: 2px; width: 100%; background: #EEF0F5; border-radius: 7px; overflow: hidden; }
.abs-regua span { display: block; height: 100%; min-width: 3px; }
.abs-legenda { display: flex; flex-wrap: wrap; gap: 0.4rem 1.2rem; margin-top: 0.7rem; font-size: 0.88rem; color: #172033; }
.abs-legenda i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 6px; vertical-align: -1px; }
.abs-legenda em { font-style: normal; color: #5B6578; margin-left: 4px; }

.abs-table { width: 100%; border-collapse: collapse; font-size: 0.93rem; background: #fff;
  border: 1px solid #E3E7EE; border-radius: 12px; overflow: hidden; }
.abs-table th { text-align: left; font-weight: 500; color: #5B6578; padding: 0.65rem 0.9rem; border-bottom: 1px solid #E3E7EE; background: #FAFBFC; }
.abs-table td { padding: 0.6rem 0.9rem; border-bottom: 1px solid #EEF0F5; vertical-align: middle; }
.abs-table tr:last-child td { border-bottom: 0; }
.abs-table .num { text-align: right; white-space: nowrap; }
.abs-table .sub { color: #5B6578; font-size: 0.82rem; }
.abs-table .barra { width: 34%; min-width: 140px; }
.abs-table .barra .abs-regua { height: 10px; }
.abs-chip { display: inline-block; padding: 0.08rem 0.55rem; border-radius: 6px; font-size: 0.8rem; font-weight: 500; }
.abs-chip.ok { background: #E4F4EA; color: #1E7A4A; }
.abs-chip.warn { background: #FFF1CC; color: #8A5F00; }
.abs-chip.bad { background: #FBE3E1; color: #B3261E; }
.abs-chip.neutro { background: #EEF0F5; color: #5B6578; }
.abs-vazio { color: #5B6578; padding: 1.2rem 0; }
</style>
"""


def aplicar() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def esc(x) -> str:
    return html.escape(str(x), quote=True)


def pct(x, casas: int = 1) -> str:
    if x is None or x != x:
        return "—"
    return f"{x * 100:.{casas}f}".replace(".", ",") + "%"


def num(x, casas: int = 1) -> str:
    return f"{x:.{casas}f}".replace(".", ",")


def regua(verde: float, amarelo: float, vermelho: float, escala: float | None = None) -> str:
    """Barra segmentada. 'escala' é o valor que ocupa 100% da largura (None = a soma dos três)."""
    base = escala or (verde + amarelo + vermelho)
    if base <= 0:
        return '<div class="abs-regua"></div>'
    partes = []
    for (nome, cor), v in zip(CORES, (verde, amarelo, vermelho)):
        if v > 0:
            partes.append(f'<span style="width:{min(v / base, 1) * 100:.2f}%;background:{cor}" title="{nome}: {pct(v, 2)}"></span>')
    return f'<div class="abs-regua">{"".join(partes)}</div>'


def legenda(verde: float, amarelo: float, vermelho: float) -> str:
    itens = "".join(f'<span><i style="background:{cor}"></i>{nome}<em>{pct(v, 2)}</em></span>'
                    for (nome, cor), v in zip(CORES, (verde, amarelo, vermelho)))
    return f'<div class="abs-legenda">{itens}</div>'


def kpi(rotulo: str, total: float, nota: str, verde: float, amarelo: float, vermelho: float,
        laterais: list[tuple[str, str]]) -> str:
    lado = "".join(f'<div class="abs-stat"><b class="abs-num">{esc(v)}</b><span>{esc(t)}</span></div>' for t, v in laterais)
    return (f'<div class="abs-kpi"><div class="abs-kpi-main">'
            f'<div class="abs-kpi-label">{esc(rotulo)}</div>'
            f'<div class="abs-kpi-value abs-num">{pct(total)}</div>'
            f'<div class="abs-kpi-note">{esc(nota)}</div>'
            f'{regua(verde, amarelo, vermelho)}{legenda(verde, amarelo, vermelho)}</div>'
            f'<div class="abs-kpi-side">{lado}</div></div>')


def tabela_ranking(linhas: list[dict], rotulo_primeira: str, escala: float) -> str:
    """linhas: nome, sub, previstos, dias, minutos, total, verde, amarelo, vermelho (frações)."""
    cab = (f"<tr><th>{esc(rotulo_primeira)}</th><th class='num'>Dias previstos</th><th class='num'>Ausências (dias)</th>"
           "<th class='num'>Intrajornada (min)</th><th class='num'>ABS total</th><th>Composição</th></tr>")
    corpo = []
    for r in linhas:
        sub = f'<div class="sub">{esc(r["sub"])}</div>' if r.get("sub") else ""
        corpo.append(
            f'<tr><td>{esc(r["nome"])}{sub}</td><td class="num abs-num">{r["previstos"]:.0f}</td>'
            f'<td class="num abs-num">{num(r["dias"])}</td><td class="num abs-num">{r["minutos"]:.0f}</td>'
            f'<td class="num abs-num"><b>{pct(r["total"])}</b></td>'
            f'<td class="barra">{regua(r["verde"], r["amarelo"], r["vermelho"], escala)}</td></tr>')
    return f'<table class="abs-table">{cab}{"".join(corpo)}</table>'


def chip(texto: str, tom: str = "neutro") -> str:
    return f'<span class="abs-chip {tom}">{esc(texto)}</span>'
