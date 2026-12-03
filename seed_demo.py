"""Cria um banco de DEMONSTRAÇÃO com pessoas e ocorrências fictícias. Nunca use com dados reais."""
import datetime as dt
import random
import sys

from abs_core.holidays_br import semear_feriados
from abs_core.services import Actor, Service
from abs_core.store import Store

NOMES = ["Ana Lima", "Bruno Costa", "Carla Dias", "Diego Rocha", "Elisa Moraes", "Fabio Nunes", "Gabi Torres",
         "Hugo Alves", "Iara Mendes", "João Pires", "Karina Melo", "Lucas Faria", "Marina Cruz", "Nelson Reis",
         "Olivia Prado", "Paulo Vieira", "Quezia Barros", "Rafael Dantas"]


def criar(caminho: str = "demo.db", hoje: dt.date | None = None) -> Service:
    hoje = hoje or dt.date.today()
    rnd = random.Random(7)
    store = Store(caminho)
    sv = Service(store, hoje=lambda: hoje)
    coord = Actor("coord@demo.com", "Coordenação Demo", "coordenacao")
    for ano in (hoje.year - 1, hoje.year, hoje.year + 1):
        semear_feriados(store, ano)
    equipes = [store.insert("teams", {"nome": n}) for n in ("Equipe Aurora", "Equipe Brisa", "Equipe Cobalto")]
    sv.salvar_usuario(coord, "coord@demo.com", "Coordenação Demo", "coordenacao")
    sv.salvar_usuario(coord, "geral@demo.com", "Líder Geral Demo", "tl_global")
    for i, eq in enumerate(equipes):
        sv.salvar_usuario(coord, f"tl{i + 1}@demo.com", f"Líder {i + 1} Demo", "tl", eq)
    inicio = dt.date(hoje.year, max(1, hoje.month - 2), 1)
    ids = []
    for i, nome in enumerate(NOMES):
        ids.append(sv.cadastrar_assistente(coord, nome, f"{nome.split()[0].lower()}@demo.com", equipes[i % 3],
                                           i % 5 == 4, inicio))
    if hoje.day > 21:  # férias de uma assistente, lançadas antes das ocorrências para não conflitar
        sv.lancar_ferias(coord, ids[0], hoje - dt.timedelta(days=20), hoje - dt.timedelta(days=16))
    tipos_dia = ["Atestado", "Falta injustificada", "Falta justificada"]
    tipos_min = ["Atraso", "Entrou mais tarde", "Saiu mais cedo", "Problema com internet", "Falta de energia"]
    cal = sv.calendario()
    d = inicio
    while d < hoje:
        if d.weekday() < 5:
            for aid in ids:
                if cal.off_reason(aid, d):
                    continue
                r = rnd.random()
                try:
                    if r < 0.025:
                        sv.lancar_ocorrencia(coord, aid, d, rnd.choice(tipos_dia))
                    elif r < 0.07:
                        sv.lancar_ocorrencia(coord, aid, d, rnd.choice(tipos_min), minutos=rnd.choice([15, 30, 45, 60, 120]),
                                             justificada=rnd.random() < 0.6)
                except Exception:
                    pass
        d += dt.timedelta(days=1)
    # revisa tudo, menos os 3 últimos dias úteis de cada equipe (para o painel mostrar pendências)
    for eq in equipes:
        feitos = [x for x in cal.team_workdays(eq, inicio, hoje - dt.timedelta(days=1))]
        if len(feitos) > 3:
            sv.revisar_dias(coord, eq, feitos[0], feitos[-4])
    return sv


if __name__ == "__main__":
    caminho = sys.argv[1] if len(sys.argv) > 1 else "demo.db"
    sv = criar(caminho)
    print(f"Banco de demonstração criado em {caminho}")
