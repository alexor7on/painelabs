"""Feriados padrão: nacionais, estadual de SP e municipais de São Paulo (capital)."""
import datetime as dt

from dateutil.easter import easter


def feriados_padrao(ano: int) -> list[tuple[dt.date, str]]:
    pascoa = easter(ano)
    d = dt.date
    itens = [
        (d(ano, 1, 1), "Confraternização Universal"),
        (d(ano, 1, 25), "Aniversário de São Paulo"),
        (pascoa - dt.timedelta(days=2), "Sexta-feira Santa"),
        (d(ano, 4, 21), "Tiradentes"),
        (d(ano, 5, 1), "Dia do Trabalho"),
        (d(ano, 7, 9), "Revolução Constitucionalista (SP)"),
        (pascoa + dt.timedelta(days=60), "Corpus Christi"),
        (d(ano, 9, 7), "Independência do Brasil"),
        (d(ano, 10, 12), "Nossa Senhora Aparecida"),
        (d(ano, 11, 2), "Finados"),
        (d(ano, 11, 15), "Proclamação da República"),
        (d(ano, 11, 20), "Consciência Negra"),
        (d(ano, 12, 25), "Natal"),
    ]
    return sorted(itens)


def semear_feriados(store, ano: int, criado_por: str = "sistema") -> int:
    """Insere os feriados padrão do ano que ainda não existem. Retorna quantos foram criados."""
    existentes = store.table("exceptions")
    ja = set()
    for r in existentes.itertuples():
        if r.tipo == "Feriado" and r.escopo == "Todos":
            ja.add((r.data_inicio, r.nome))
    criados = 0
    for data, nome in feriados_padrao(ano):
        if (data, nome) in ja:
            continue
        store.insert("exceptions", {
            "tipo": "Feriado", "nome": nome, "data_inicio": data, "data_fim": data,
            "escopo": "Todos", "team_id": None, "assistant_id": None,
            "padrao": 1, "criado_por": criado_por,
        })
        criados += 1
    return criados
