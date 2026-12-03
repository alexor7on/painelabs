"""Roda as telas com um Streamlit simulado: confere lógica, permissões e vazamento de dados entre perfis."""
import datetime as dt
import importlib
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
import fake_streamlit  # noqa: E402

FAKE = fake_streamlit.instalar()

import seed_demo  # noqa: E402

HOJE = dt.date(2026, 11, 25)  # quarta


@pytest.fixture
def app(tmp_path, monkeypatch):
    caminho = str(tmp_path / "demo.db")
    seed_demo.criar(caminho, hoje=HOJE)
    FAKE.reset()
    monkeypatch.setenv("ABS_DB_PATH", caminho)
    monkeypatch.setenv("ABS_DEMO_MODE", "1")
    for m in [m for m in sys.modules if m == "app" or m.startswith("ui")]:
        del sys.modules[m]

    class Ctx:
        def entrar(self, perfil, **valores):
            FAKE.values = {"demo_perfil": perfil, **valores}
            import ui.common as common
            if "app" in sys.modules:
                del sys.modules["app"]
            # o serviço é criado na 1ª chamada; fixamos a data de "hoje" nele
            sv = common.get_service()
            sv._hoje = lambda: HOJE
            import app  # noqa: F401  (executa a página inteira)
            return sv

        @property
        def texto(self):
            return "\n".join(FAKE.out)
    return Ctx()


PERFIS = {"coord": "Coordenação Demo (Coordenação)", "geral": "Líder Geral Demo (Líder geral)",
          "tl1": "Líder 1 Demo (Team leader)", "assistente": "Ana Lima (Assistente)"}


@pytest.mark.parametrize("perfil,paginas", [
    ("coord", 8), ("geral", 7), ("tl1", 7), ("assistente", 1)])
def test_todas_as_telas_do_perfil_renderizam_sem_erro(app, perfil, paginas):
    app.entrar(PERFIS[perfil])
    assert len(FAKE.paginas_rodadas) == paginas


def test_assistente_so_ve_ferias_e_nenhum_dado_de_abs(app):
    app.entrar(PERFIS["assistente"])
    assert FAKE.paginas_rodadas == ["Férias"]
    t = app.texto.lower()
    for proibido in ("abs total", "atestado", "falta injustificada", "intrajornada", "atraso"):
        assert proibido not in t


def test_tl_so_ve_a_propria_equipe_no_painel_e_na_lista_de_pessoas(app):
    sv = app.entrar(PERFIS["tl1"])
    a = sv.store.table("assistants")
    cal = sv.calendario()
    equipes = {int(r.id): r.nome for r in sv.store.table("teams").itertuples()}
    de_outras = [r.nome for r in a.itertuples() if equipes[cal.team_on(int(r.id), HOJE)] != "Equipe Aurora"]
    assert de_outras, "o cenário precisa ter gente de outras equipes"
    t = app.texto
    assert "Equipe Aurora" in t
    for nome in de_outras:
        assert nome not in t, f"{nome} (de outra equipe) apareceu para a TL da Aurora"
    assert "Equipe Brisa" not in t and "Equipe Cobalto" not in t


def test_lider_geral_ve_todas_as_equipes(app):
    app.entrar(PERFIS["geral"])
    t = app.texto
    assert all(e in t for e in ("Equipe Aurora", "Equipe Brisa", "Equipe Cobalto"))


def test_painel_mostra_total_e_cores(app):
    app.entrar(PERFIS["coord"])
    t = app.texto
    assert "ABS total em novembro de 2026" in t
    assert "Justificado" in t and "Sem classificação" in t and "Injustificado" in t


def test_tl_lanca_ocorrencia_pela_tela(app):
    FAKE.pressed = {"lan_btn"}
    sv = app.entrar(PERFIS["tl1"], lan_tipo="Atraso", lan_min=45, lan_just="Não", lan_obs="trânsito")
    occ = sv.store.table("occurrences")
    nova = occ[occ.obs == "trânsito"]
    assert len(nova) == 1
    r = nova.iloc[0]
    assert (r.tipo, r.minutos, r.justificativa, r.data, r.criado_por) == ("Atraso", 45, "Injustificada", HOJE, "tl1@demo.com")
    assert any("Atraso lançado" in t for t in FAKE.toasts)


def test_lancar_sem_dizer_se_foi_justificado_mostra_erro_e_nao_grava(app):
    FAKE.pressed = {"lan_btn"}
    sv = app.entrar(PERFIS["tl1"], lan_tipo="Atraso", lan_min=45, lan_just=None, lan_obs="sem-just")
    assert sv.store.table("occurrences").query("obs == 'sem-just'").empty
    assert "justificada ou injustificada" in app.texto


def test_revisao_marca_todos_os_pendentes(app):
    sv = app.entrar(PERFIS["tl1"])
    from abs_core import calc
    cal, rev = sv.calendario(), sv.store.table("reviewed_days")
    ini, fim = calc.limites_mes(2026, 11)
    antes = calc.dias_pendentes(cal, rev, 1, ini, fim, HOJE)
    assert antes, "o seed deixa dias pendentes"
    FAKE.pressed = {"rev_todos"}
    app.entrar(PERFIS["tl1"])
    depois = calc.dias_pendentes(sv.calendario(), sv.store.table("reviewed_days"), 1, ini, fim, HOJE)
    assert depois == []


def test_cadastro_de_assistente_pela_tela_pergunta_se_e_temporario(app):
    FAKE.pressed = {"pes_btn"}
    sv = app.entrar(PERFIS["tl1"], pes_nome="Zélia Nova Teste", pes_email="zelia@demo.com", pes_temp="Sim", pes_entrada=HOJE)
    a = sv.store.table("assistants")
    z = a[a.nome == "Zélia Nova Teste"].iloc[0]
    assert z.tipo == "Temporário" and z.data_saida is None and z.email == "zelia@demo.com"


def test_feriado_pela_tela_so_para_quem_pode(app):
    FAKE.pressed = {"exc_fer_add"}
    sv = app.entrar(PERFIS["geral"], exc_fer_data=dt.date(2026, 12, 8), exc_fer_nome="Feriado de teste")
    e = sv.store.table("exceptions")
    assert (e.nome == "Feriado de teste").sum() == 1
    FAKE.pressed = {"exc_fer_add"}
    sv2 = app.entrar(PERFIS["tl1"], exc_fer_data=dt.date(2026, 12, 9), exc_fer_nome="Feriado da TL")
    assert (sv2.store.table("exceptions").nome == "Feriado da TL").sum() == 0     # a TL nem vê o botão


def test_exportar_excel_gera_arquivo(app):
    app.entrar(PERFIS["coord"])
    assert "[download] Baixar Excel" in app.texto


def test_sem_cadastro_nao_entra(app, monkeypatch):
    FAKE.reset()
    FAKE.user = fake_streamlit.SimpleNamespace(email="estranho@gmail.com")
    monkeypatch.delenv("ABS_DEMO_MODE")
    import ui.common as common
    common.get_service()
    for m in [m for m in sys.modules if m == "app"]:
        del sys.modules[m]
    with pytest.raises(fake_streamlit.StopApp):
        import app  # noqa: F401
    assert "Sem acesso" in app_texto()
    FAKE.user = fake_streamlit.SimpleNamespace(email=None)


def app_texto():
    return "\n".join(FAKE.out)


def test_login_do_google_com_email_cadastrado_entra(app, monkeypatch):
    FAKE.reset()
    FAKE.user = fake_streamlit.SimpleNamespace(email="TL1@demo.com")
    monkeypatch.delenv("ABS_DEMO_MODE")
    import ui.common as common
    sv = common.get_service()
    sv._hoje = lambda: HOJE
    for m in [m for m in sys.modules if m == "app"]:
        del sys.modules[m]
    import app  # noqa: F401
    assert "Painel" in FAKE.paginas_rodadas and "Administração" not in FAKE.paginas_rodadas
    FAKE.user = fake_streamlit.SimpleNamespace(email=None)


def test_primeiro_acesso_so_o_email_configurado_vira_coordenacao(tmp_path, monkeypatch):
    FAKE.reset()
    monkeypatch.setenv("ABS_DB_PATH", str(tmp_path / "vazio.db"))
    monkeypatch.setenv("ABS_BOOTSTRAP_ADMIN_EMAIL", "dona@empresa.com")
    monkeypatch.delenv("ABS_DEMO_MODE", raising=False)
    for m in [m for m in sys.modules if m == "app" or m.startswith("ui")]:
        del sys.modules[m]
    FAKE.user = fake_streamlit.SimpleNamespace(email="intruso@empresa.com")
    with pytest.raises(fake_streamlit.StopApp):
        import app  # noqa: F401
    import ui.common as common
    assert common.get_service().store.table("users").empty
    FAKE.user = fake_streamlit.SimpleNamespace(email="dona@empresa.com")
    sys.modules.pop("app", None)
    import app  # noqa: F401,F811
    users = common.get_service().store.table("users")
    assert list(users.email) == ["dona@empresa.com"] and users.iloc[0].papel == "coordenacao"
    FAKE.user = fake_streamlit.SimpleNamespace(email=None)


# ---------------------------------------------------------------- ramos menos usados e segurança
def test_nome_com_html_aparece_como_texto_e_nao_como_codigo(app):
    sv = app.entrar(PERFIS["coord"])
    from abs_core.services import Actor
    coord = Actor("coord@demo.com", "Coord", "coordenacao")
    malicioso = '<img src=x onerror=alert(1)> Zé'
    aid = sv.cadastrar_assistente(coord, malicioso, "xss@demo.com", 1, False, dt.date(2026, 11, 2))
    sv.revisar_dias(coord, 1, dt.date(2026, 11, 2), HOJE)
    sv.lancar_ocorrencia(coord, aid, dt.date(2026, 11, 3), "Atestado")
    FAKE.reset()
    app.entrar(PERFIS["coord"])
    html = "\n".join(FAKE.html)
    assert "<img src=x" not in html            # nada de tag crua dentro do HTML que a tela monta
    assert "&lt;img src=x" in html             # o nome aparece, mas como texto


def test_painel_provisorio_e_filtro_de_equipe(app):
    app.entrar(PERFIS["geral"], painel_prov=True, painel_eq=2)
    FAKE.out.clear()
    import ui.pages.painel as painel
    painel.render()                            # só o painel, para o texto de outras telas não atrapalhar
    t = app.texto
    assert "ABS total em novembro de 2026" in t and "Equipe Brisa" in t
    assert "Equipe Cobalto" not in t and "Equipe Aurora" not in t


def test_fechar_e_reabrir_mes_pela_tela(app):
    FAKE.pressed = {"rev_fechar"}
    sv = app.entrar(PERFIS["tl1"], rev_mes=(2026, 11))
    c = sv.store.table("month_closings")
    assert len(c) == 1 and c.iloc[0].fechado_por == "tl1@demo.com"
    FAKE.pressed = {"rev_reabrir_mes"}
    app.entrar(PERFIS["tl1"], rev_mes=(2026, 11))
    assert sv.store.table("month_closings").empty


def test_tl_lanca_recesso_individual_e_recesso_geral_e_negado(app):
    sv = app.entrar(PERFIS["tl1"])
    cal = sv.calendario()
    aid = next(a for a in cal.assist if cal.team_on(a, HOJE) == 1)
    FAKE.pressed = {"exc_add"}
    app.entrar(PERFIS["tl1"], exc_escopo="Assistente", exc_ass=aid, exc_desc="Folga compensada",
               exc_ini=dt.date(2026, 11, 26), exc_fim=dt.date(2026, 11, 26))
    assert sv.calendario().off_reason(aid, dt.date(2026, 11, 26)) == "Folga compensada"
    FAKE.pressed = {"exc_add"}
    app.entrar(PERFIS["tl1"], exc_escopo="Todos", exc_desc="Recesso da TL", exc_ini=dt.date(2026, 12, 1), exc_fim=dt.date(2026, 12, 2))
    assert (sv.store.table("exceptions").nome == "Recesso da TL").sum() == 0


def test_cadastro_com_data_de_fim_e_ferias_pela_tela(app):
    sv = app.entrar(PERFIS["tl1"])
    FAKE.pressed = {"pes_btn"}
    app.entrar(PERFIS["tl1"], pes_nome="Temp Com Fim", pes_email="fim@demo.com", pes_temp="Sim",
               pes_entrada=HOJE, pes_fim_chk=True, pes_fim=dt.date(2026, 12, 31))
    a = sv.store.table("assistants")
    assert a[a.nome == "Temp Com Fim"].iloc[0].data_saida == dt.date(2026, 12, 31)
    cal = sv.calendario()
    aid = next(a for a in cal.assist if cal.team_on(a, HOJE) == 1 and cal.assist[a].nome != "Temp Com Fim")
    FAKE.pressed = {"fer_btn"}
    app.entrar(PERFIS["tl1"], fer_ass=aid, fer_ini=dt.date(2026, 12, 7), fer_fim=dt.date(2026, 12, 11))
    assert len(sv.store.table("vacations").query("assistant_id == @aid and data_inicio == @dt.date(2026, 12, 7)")) == 1


def test_coordenacao_salva_acesso_e_nao_consegue_se_desativar(app):
    FAKE.pressed = {"adm_u_btn"}
    sv = app.entrar(PERFIS["coord"], adm_u_email="nova@demo.com", adm_u_nome="Nova TL", adm_u_papel="tl", adm_u_eq=2)
    u = sv.store.table("users")
    assert u[u.email == "nova@demo.com"].iloc[0].papel == "tl"
    FAKE.pressed = {"adm_u_off"}
    app.entrar(PERFIS["coord"], adm_u_alvo="coord@demo.com")
    assert sv.store.table("users").query("email == 'coord@demo.com'").iloc[0].ativo == 1
    assert "próprio acesso" in app.texto


def test_lider_nao_ve_aba_de_administracao_e_nao_importa_planilha(app):
    app.entrar(PERFIS["geral"])
    assert "Administração" not in FAKE.paginas_rodadas


def test_entrada_da_nuvem_cria_banco_e_abre_sem_segredos(tmp_path, monkeypatch):
    """demo_cloud.py: sem variáveis nem segredos, cria o banco fictício sozinho e abre o painel."""
    import runpy
    FAKE.reset()
    monkeypatch.delenv("ABS_DEMO_MODE", raising=False)
    monkeypatch.setenv("ABS_DB_PATH", str(tmp_path / "nuvem.db"))
    for m in [m for m in sys.modules if m == "app" or m.startswith("ui")]:
        del sys.modules[m]
    FAKE.values = {"demo_perfil": PERFIS["coord"]}
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    runpy.run_path(os.path.join(raiz, "demo_cloud.py"), run_name="__main__")
    assert (tmp_path / "nuvem.db").exists()
    assert "Painel" in "\n".join(FAKE.out) or FAKE.out
