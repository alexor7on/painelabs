"""Importa o histórico da planilha 'Controle de ABS' (abas mensais + aba Intrajornada)."""
from __future__ import annotations

import calendar as pycal
import csv
import datetime as dt
import io
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .calc import UM_DIA, daterange
from .config import JUST_I, JUST_J, JUST_N, MESES_PT
from .holidays_br import feriados_padrao, semear_feriados

MARCADOR = "importado da planilha"


def norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip().lower()


def proximo_dia_util(d: dt.date) -> dt.date:
    d += UM_DIA
    while d.weekday() >= 5:
        d += UM_DIA
    return d


def juntar_periodos(datas) -> list[tuple[dt.date, dt.date]]:
    """Junta dias úteis consecutivos (sexta -> segunda conta como consecutivo)."""
    out: list[list[dt.date]] = []
    for d in sorted(set(datas)):
        if out and proximo_dia_util(out[-1][1]) == d:
            out[-1][1] = d
        else:
            out.append([d, d])
    return [(a, b) for a, b in out]


# ----------------------------------------------------------------- leitura
def ler_dump(caminho: str) -> dict[str, list[list[str]]]:
    """Lê o texto exportado (blocos '## Sheet name: X' seguidos de CSV)."""
    texto = open(caminho, encoding="utf-8").read()
    partes = re.split(r"^## Sheet name: (.*)$", texto, flags=re.M)
    return {partes[i].strip(): list(csv.reader(io.StringIO(partes[i + 1]))) for i in range(1, len(partes), 2)}


def ler_xlsx(caminho: str) -> dict[str, list[list[str]]]:
    import openpyxl
    wb = openpyxl.load_workbook(caminho, data_only=True)
    folhas = {}
    for ws in wb.worksheets:
        linhas = []
        for row in ws.iter_rows(values_only=True):
            linhas.append([_celula(v) for v in row])
        folhas[ws.title.strip()] = linhas
    return folhas


def _celula(v) -> str:
    if v is None:
        return ""
    if isinstance(v, dt.datetime):
        return v.strftime("%Y-%m-%d") if v.hour == v.minute == 0 else v.strftime("%H:%M")
    if isinstance(v, dt.date):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, dt.time):
        return f"{v.hour}:{v.minute:02d}"
    if isinstance(v, dt.timedelta):
        m = int(v.total_seconds() // 60)
        return f"{m // 60}:{m % 60:02d}"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _mes_ref(linhas) -> tuple[int, int] | None:
    for r in linhas:
        if r and norm(r[0]).startswith("mes/ano") and len(r) > 1:
            v = r[1].strip()
            m = re.match(r"(\d{4})-(\d{2})", v)
            if m:
                return int(m[1]), int(m[2])
            m = re.match(r"([A-Za-zÀ-ú]+)\s*/\s*(\d{4})", v)
            if m and norm(m[1]) in [norm(x) for x in MESES_PT]:
                return int(m[2]), [norm(x) for x in MESES_PT].index(norm(m[1])) + 1
    return None


def _classificar(valor: str):
    """Traduz o texto da célula para (tipo_do_sistema | marcador)."""
    n = norm(valor)
    if n == "":
        return "vazio"
    fixos = {"presenca": "presenca", "folga": "folga", "feriado": "feriado", "ferias": "ferias",
             "desligamento": "desligamento", "admissao": "admissao", "cs": "cs", "atestado": "Atestado",
             "falta": "Falta injustificada"}
    if n in fixos:
        return fixos[n]
    if "energia" in n:
        return "Falta de energia"
    if "internet" in n:
        return "Problema com internet"
    if "saida antecipada" in n:
        return "Saiu mais cedo"
    if "entrada mais tarde" in n:
        return "Entrou mais tarde"
    if "declaracao de horas" in n:
        return "Declaração de horas"
    return "desconhecido"


def _duracao_min(txt: str) -> int | None:
    m = re.match(r"^\s*(\d+):(\d{2})", txt or "")
    return int(m[1]) * 60 + int(m[2]) if m else None


def _base_intrajornada(folhas) -> dict[tuple[str, dt.date], tuple[int, str]]:
    """Minutos e observação de cada lançamento da aba Intrajornada: {(nome, data): (min, obs)}."""
    out = {}
    for nome, linhas in folhas.items():
        if norm(nome) != "intrajornada":
            continue
        cab = next((i for i, r in enumerate(linhas)
                    if "data" in [norm(c) for c in r] and "assistente" in [norm(c) for c in r]), None)
        if cab is None:
            continue
        cols = [norm(c) for c in linhas[cab]]
        ix = {k: cols.index(k) for k in ("data", "assistente") if k in cols}
        i_dur = next((i for i, c in enumerate(cols) if c.startswith("duracao (hh")), None)
        i_obs = next((i for i, c in enumerate(cols) if c.startswith("observ")), None)
        for r in linhas[cab + 1:]:
            if len(r) <= max(ix.values()) or not r[ix["data"]].strip():
                if not any(r):
                    break
                continue
            txt = r[ix["data"]].strip()
            m = re.match(r"(\d{2})/(\d{2})/(\d{4})", txt) or None
            try:
                data = dt.date(int(m[3]), int(m[2]), int(m[1])) if m else dt.date.fromisoformat(txt[:10])
            except ValueError:
                continue
            minutos = _duracao_min(r[i_dur]) if i_dur is not None and i_dur < len(r) else None
            obs = r[i_obs].strip() if i_obs is not None and i_obs < len(r) else ""
            out[(norm(r[ix["assistente"]]), data)] = (minutos or 0, obs)
    return out


# ----------------------------------------------------------------- plano
@dataclass
class Plano:
    equipes: list[str] = field(default_factory=list)
    assistentes: list[dict] = field(default_factory=list)       # nome, data_entrada, data_saida, equipes[(data, nome_equipe)]
    ocorrencias: list[dict] = field(default_factory=list)
    ferias: list[dict] = field(default_factory=list)
    excecoes: list[dict] = field(default_factory=list)
    dias_revisados: list[tuple[str, dt.date]] = field(default_factory=list)   # (equipe, data)
    anos: list[int] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    resumo: dict = field(default_factory=dict)


def montar_plano(folhas: dict[str, list[list[str]]]) -> Plano:
    plano = Plano()
    base_intra = _base_intrajornada(folhas)
    meses = []
    for nome, linhas in folhas.items():
        ref = _mes_ref(linhas)
        cab = next((i for i, r in enumerate(linhas) if len(r) > 1 and norm(r[0]) == "team leader" and norm(r[1]) == "assistente"), None)
        if ref and cab is not None:
            meses.append((ref, nome, linhas, cab))
    meses.sort()
    if not meses:
        raise ValueError("Não encontrei abas mensais no formato esperado (colunas 'Team Leader' e 'Assistente').")
    plano.anos = sorted({r[0] for r, *_ in meses} | {meses[-1][0][0] + 1})
    feriados = {}
    for ano in plano.anos:
        feriados.update({d: n for d, n in feriados_padrao(ano)})

    pessoas: dict[str, dict] = {}
    ignorados = Counter()
    sem_minutos, sem_classificacao = [], []
    folgas_pessoa: dict[str, list[dt.date]] = defaultdict(list)
    cs_pessoa: dict[str, list[dt.date]] = defaultdict(list)
    ferias_pessoa: dict[str, list[dt.date]] = defaultdict(list)
    feriados_planilha: dict[dt.date, int] = Counter()
    ultimo_mes_com_dados = None
    equipes = []

    for (ano, mes), nome_aba, linhas, cab in meses:
        dias_no_mes = pycal.monthrange(ano, mes)[1]
        colunas = {i: int(c) for i, c in enumerate(linhas[cab]) if c.strip().isdigit() and 1 <= int(c) <= 31}
        fim_dados = next((i for i, r in enumerate(linhas) if i > cab and r and norm(r[0]).startswith("calculo")), len(linhas))
        linhas_pessoas = []
        for r in linhas[cab + 1:fim_dados]:
            if not any(c.strip() for c in r):
                continue
            equipe, nome = r[0].strip(), re.sub(r"\s+", " ", r[1]).strip() if len(r) > 1 else ""
            if not equipe or not nome:
                plano.avisos.append(f"{nome_aba.strip()}: uma linha sem equipe e sem nome (com {sum(1 for c in r[2:32] if c.strip())} dia(s) preenchido(s)) foi ignorada.")
                continue
            linhas_pessoas.append((equipe, nome, r))
        if not linhas_pessoas:
            continue
        for equipe, _n, _r in linhas_pessoas:
            if equipe not in equipes:
                equipes.append(equipe)
        tem_dado = any(_classificar(r[i]) != "vazio" for _e, _n, r in linhas_pessoas for i in colunas if i < len(r))
        if tem_dado:
            ultimo_mes_com_dados = (ano, mes)
            if dias_no_mes > max(colunas.values()):
                faltam = [dt.date(ano, mes, d) for d in range(max(colunas.values()) + 1, dias_no_mes + 1)]
                uteis = [d for d in faltam if d.weekday() < 5 and d not in feriados]
                if uteis:
                    plano.avisos.append(
                        f"{nome_aba.strip()}: a planilha não tem coluna para o dia {', '.join(str(d.day) for d in uteis)}. "
                        "Esse dia fica como pendente de revisão para cada equipe.")

        vistos_no_mes = set()
        for equipe, nome, r in linhas_pessoas:
            chave = norm(nome)
            vistos_no_mes.add(chave)
            p = pessoas.setdefault(chave, {"nome": nome, "meses": [], "equipes": [], "entrada": None,
                                           "saida": None, "primeiro_mes": (ano, mes)})
            p["meses"].append((ano, mes))
            if not p["equipes"] or p["equipes"][-1][1] != equipe:
                p["equipes"].append((dt.date(ano, mes, 1), equipe))
            ultima_adm = None
            for i, dia in colunas.items():
                if dia > dias_no_mes or i >= len(r):
                    continue
                data = dt.date(ano, mes, dia)
                cls = _classificar(r[i])
                util = data.weekday() < 5 and data not in feriados
                if cls == "admissao":
                    ultima_adm = data
                elif cls == "desligamento":
                    if p["saida"] is None:
                        p["saida"] = data - UM_DIA
                elif cls == "ferias":
                    ferias_pessoa[chave].append(data) if data.weekday() < 5 else None
                elif cls == "folga":
                    if util:
                        folgas_pessoa[chave].append(data)
                elif cls == "cs":
                    if data.weekday() < 5:
                        cs_pessoa[chave].append(data)
                elif cls == "feriado":
                    feriados_planilha[data] += 1
                elif cls == "desconhecido":
                    sem_classificacao.append(f"{nome} em {data:%d/%m/%Y}: '{r[i].strip()}'")
                elif cls not in ("presenca", "vazio"):
                    tipo = cls
                    if not util:
                        ignorados[tipo] += 1
                        continue
                    ocorr = {"chave": chave, "data": data, "tipo": tipo, "minutos": None,
                             "justificativa": None, "obs": f"Importado da planilha ({nome_aba.strip()})"}
                    if tipo == "Atestado":
                        ocorr["justificativa"] = JUST_J
                    elif tipo == "Falta injustificada":
                        ocorr["justificativa"] = JUST_I
                        ocorr["obs"] += "; justificativa não informada na planilha"
                    else:
                        minutos, obs = base_intra.get((chave, data), (0, ""))
                        ocorr["minutos"] = minutos
                        n = norm(obs)
                        if tipo == "Declaração de horas" or ("justific" in n and "injustific" not in n):
                            ocorr["justificativa"] = JUST_J
                        elif "injustific" in n:
                            ocorr["justificativa"] = JUST_I
                        else:
                            ocorr["justificativa"] = JUST_N
                            if tipo not in ("Problema com internet", "Falta de energia"):
                                ocorr["obs"] += "; justificativa não informada na planilha"
                        if obs:
                            ocorr["obs"] += f"; {obs}"
                        if not minutos:
                            sem_minutos.append(f"{nome} em {data:%d/%m/%Y} ({tipo})")
                            ocorr["obs"] += "; minutos não informados na planilha, preencher"
                    plano.ocorrencias.append(ocorr)
            if ultima_adm:
                p["entrada"] = proximo_dia_util(ultima_adm) if ultima_adm.weekday() < 5 else proximo_dia_util(ultima_adm)

        # dias revisados: dia útil em que todas as pessoas da equipe têm algo preenchido
        por_equipe = defaultdict(list)
        for equipe, nome, r in linhas_pessoas:
            por_equipe[equipe].append(r)
        for equipe, rs in por_equipe.items():
            for i, dia in colunas.items():
                if dia > dias_no_mes:
                    continue
                data = dt.date(ano, mes, dia)
                if data.weekday() >= 5 or data in feriados:
                    continue
                if all(i < len(r) and r[i].strip() for r in rs):
                    plano.dias_revisados.append((equipe, data))

    # contratos: quem aparece depois da primeira aba entrou naquele mês; quem some saiu
    primeiro = meses[0][0]
    ultimo = ultimo_mes_com_dados or meses[-1][0]
    for chave, p in pessoas.items():
        if p["entrada"] is None and p["primeiro_mes"] != primeiro:
            p["entrada"] = dt.date(*p["primeiro_mes"], 1)
        ultimo_mes_pessoa = max(p["meses"])
        if p["saida"] is None and ultimo_mes_pessoa < ultimo:
            p["saida"] = dt.date(ultimo_mes_pessoa[0], ultimo_mes_pessoa[1], pycal.monthrange(*ultimo_mes_pessoa)[1])
            plano.avisos.append(f"{p['nome']} não aparece mais depois de {MESES_PT[ultimo_mes_pessoa[1]-1]}/{ultimo_mes_pessoa[0]}: "
                                f"importado(a) como desligado(a) em {p['saida']:%d/%m/%Y}. Confira.")
        plano.assistentes.append({
            "chave": chave, "nome": p["nome"], "data_entrada": p["entrada"], "data_saida": p["saida"],
            "equipes": p["equipes"]})

    # só mantém ocorrências em dia previsto (dentro do contrato e fora de férias/folga/CS)
    ferias_set = {k: set(v) for k, v in ferias_pessoa.items()}
    for chave, datas in ferias_pessoa.items():
        for a, b in juntar_periodos(datas):
            plano.ferias.append({"chave": chave, "data_inicio": a, "data_fim": b})
    fora = {a["chave"]: (a["data_entrada"], a["data_saida"]) for a in plano.assistentes}
    validas = []
    for o in plano.ocorrencias:
        ent, sai = fora[o["chave"]]
        if (ent and o["data"] < ent) or (sai and o["data"] > sai):
            ignorados[o["tipo"] + " (fora do contrato)"] += 1
        elif o["data"] in ferias_set.get(o["chave"], ()):
            ignorados[o["tipo"] + " (em férias)"] += 1
        else:
            validas.append(o)
    plano.ocorrencias = validas

    for datas, rotulo in ((folgas_pessoa, "Folga"), (cs_pessoa, "CS")):
        for chave, ds in datas.items():
            for a, b in juntar_periodos(ds):
                plano.excecoes.append({"tipo": "Folga", "nome": f"{rotulo} ({MARCADOR})", "data_inicio": a,
                                       "data_fim": b, "escopo": "Assistente", "chave": chave})
    for data in sorted(feriados_planilha):
        if data.weekday() < 5 and data not in feriados:
            plano.excecoes.append({"tipo": "Feriado", "nome": f"Feriado ({MARCADOR})", "data_inicio": data,
                                   "data_fim": data, "escopo": "Todos", "chave": None})
            plano.avisos.append(f"A planilha marca {data:%d/%m/%Y} como feriado e ele não está na lista padrão: foi incluído para todos.")

    plano.equipes = equipes
    if ignorados:
        plano.avisos.append("Registros da planilha que não contam como dia de trabalho (fim de semana, feriado, férias ou fora do contrato) e não foram importados: "
                            + ", ".join(f"{k}: {v}" for k, v in sorted(ignorados.items())))
    if sem_minutos:
        plano.avisos.append(f"{len(sem_minutos)} ocorrência(s) de intrajornada sem minutos na planilha (ficaram com 0 min, preencher): " + "; ".join(sem_minutos))
    if sem_classificacao:
        plano.avisos.append("Valores não reconhecidos, tratados como presença: " + "; ".join(sem_classificacao[:15]))
    plano.resumo = {
        "equipes": len(plano.equipes), "assistentes": len(plano.assistentes), "ocorrencias": len(plano.ocorrencias),
        "periodos_ferias": len(plano.ferias), "excecoes": len(plano.excecoes), "dias_revisados": len(plano.dias_revisados),
        "meses": [f"{MESES_PT[m-1]}/{a}" for (a, m), *_ in meses],
    }
    return plano


# ----------------------------------------------------------------- gravação
def aplicar_plano(store, plano: Plano, por: str = "importação") -> dict:
    """Grava o plano. Só funciona em banco vazio, para evitar duplicar o histórico."""
    if len(store.table("assistants")) or len(store.table("occurrences")):
        raise ValueError("O banco já tem assistentes ou ocorrências. A importação inicial só pode ser feita uma vez.")
    agora = dt.datetime.now().replace(microsecond=0)
    with store.transaction():
        for ano in plano.anos:
            semear_feriados(store, ano, por)
        team_id = {n: store.insert("teams", {"nome": n}) for n in plano.equipes}
        aid = {}
        for a in plano.assistentes:
            aid[a["chave"]] = store.insert("assistants", {
                "nome": a["nome"], "email": None, "tipo": "Fixo", "data_entrada": a["data_entrada"],
                "data_saida": a["data_saida"], "ativo": 0 if a["data_saida"] else 1})
            for i, (inicio, equipe) in enumerate(a["equipes"]):
                inicio = (a["data_entrada"] or dt.date(2000, 1, 1)) if i == 0 else inicio
                store.insert("assistant_teams", {"assistant_id": aid[a["chave"]], "team_id": team_id[equipe], "data_inicio": inicio})
        for o in plano.ocorrencias:
            store.insert("occurrences", {"assistant_id": aid[o["chave"]], "data": o["data"], "tipo": o["tipo"],
                                         "minutos": o["minutos"], "justificativa": o["justificativa"],
                                         "obs": o["obs"], "criado_por": por, "criado_em": agora})
        for f in plano.ferias:
            store.insert("vacations", {"assistant_id": aid[f["chave"]], "data_inicio": f["data_inicio"],
                                       "data_fim": f["data_fim"], "criado_por": por})
        for e in plano.excecoes:
            store.insert("exceptions", {"tipo": e["tipo"], "nome": e["nome"], "data_inicio": e["data_inicio"],
                                        "data_fim": e["data_fim"], "escopo": e["escopo"], "team_id": None,
                                        "assistant_id": aid[e["chave"]] if e["chave"] else None, "padrao": 0, "criado_por": por})
        for equipe, data in sorted(set(plano.dias_revisados)):
            store.insert("reviewed_days", {"team_id": team_id[equipe], "data": data, "revisado_por": por, "revisado_em": agora})
        store.insert("audit_log", {"quando": agora, "quem": por, "acao": "importou histórico", "tabela": None,
                                   "registro_id": None, "detalhe": str(plano.resumo), "team_id": None,
                                   "data_ref": None, "pos_fechamento": 0})
    return plano.resumo
