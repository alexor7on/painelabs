import datetime as dt

import pytest

from abs_core.services import Actor, PermissionDenied, Service, ValidationError
from abs_core.store import Store

D = dt.date
HOJE = D(2026, 3, 13)  # sexta


@pytest.fixture
def sv():
    store = Store()
    s = Service(store, hoje=lambda: HOJE, agora=lambda: dt.datetime(2026, 3, 13, 9, 0, 0))
    store.insert("teams", {"nome": "Equipe 1"})
    store.insert("teams", {"nome": "Equipe 2"})
    coord = Actor("coord@x.com", "Coord", "coordenacao")
    s.cadastrar_assistente(coord, "Ana Souza", "ana@x.com", 1, False, D(2026, 1, 5))
    s.cadastrar_assistente(coord, "Bia Lima", "bia@x.com", 2, True, D(2026, 1, 5))
    s.store.insert("exceptions", {"tipo": "Feriado", "nome": "Feriado teste", "data_inicio": D(2026, 3, 10),
                                  "data_fim": D(2026, 3, 10), "escopo": "Todos", "padrao": 1})
    return s


COORD = Actor("coord@x.com", "Coord", "coordenacao")
JAQUE = Actor("jaque@x.com", "Jaque", "tl_global")
TL1 = Actor("tl1@x.com", "TL 1", "tl", 1)
TL2 = Actor("tl2@x.com", "TL 2", "tl", 2)
ASSIST = Actor("ana@x.com", "Ana", "assistente")
ANA, BIA = 1, 2


# ---------------------------------------------------------------- permissões
def test_tl_so_altera_a_propria_equipe(sv):
    sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 3), "Atestado")
    with pytest.raises(PermissionDenied):
        sv.lancar_ocorrencia(TL1, BIA, D(2026, 3, 3), "Atestado")


def test_lider_geral_e_coordenacao_alteram_qualquer_equipe(sv):
    sv.lancar_ocorrencia(JAQUE, BIA, D(2026, 3, 3), "Atestado")
    sv.lancar_ocorrencia(COORD, ANA, D(2026, 3, 3), "Atestado")


def test_assistente_nao_altera_nada_e_nao_ve_abs(sv):
    assert not ASSIST.pode_ver_abs
    with pytest.raises(PermissionDenied):
        sv.lancar_ocorrencia(ASSIST, ANA, D(2026, 3, 3), "Atestado")
    with pytest.raises(PermissionDenied):
        sv.revisar_dias(ASSIST, 1, D(2026, 3, 3))
    with pytest.raises(PermissionDenied):
        sv.lancar_ferias(ASSIST, ANA, D(2026, 3, 16), D(2026, 3, 20))


def test_so_coordenacao_gerencia_usuarios_e_jornada(sv):
    with pytest.raises(PermissionDenied):
        sv.salvar_usuario(JAQUE, "n@x.com", "N", "tl", 1)
    with pytest.raises(PermissionDenied):
        sv.definir_jornada(TL1, 480)
    sv.salvar_usuario(COORD, "n@x.com", "N", "tl", 1)
    sv.definir_jornada(COORD, 480)
    assert sv.jornada == 480


def test_resolver_ator_por_email(sv):
    sv.salvar_usuario(COORD, "Jaque@X.com", "Jaque", "tl_global")
    assert sv.resolver_ator("jaque@x.com").papel == "tl_global"
    assert sv.resolver_ator("ANA@x.com").papel == "assistente"     # assistente cadastrada
    assert sv.resolver_ator("estranho@gmail.com") is None          # sem cadastro, sem acesso
    assert sv.resolver_ator("") is None


# ---------------------------------------------------------------- ocorrências
def test_validacoes_de_data(sv):
    with pytest.raises(ValidationError, match="futura"):
        sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 16), "Atestado")
    with pytest.raises(ValidationError, match="fim de semana"):
        sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 7), "Atestado")  # sábado
    with pytest.raises(ValidationError, match="Feriado teste"):
        sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 10), "Atestado")
    with pytest.raises(ValidationError, match="antes da data de entrada"):
        sv.lancar_ocorrencia(TL1, ANA, D(2026, 1, 2), "Atestado")


def test_atraso_exige_justificativa_e_minutos(sv):
    with pytest.raises(ValidationError, match="justificada ou injustificada"):
        sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 3), "Atraso", minutos=30)
    with pytest.raises(ValidationError, match="minutos"):
        sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 3), "Atraso", justificada=True)
    sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 3), "Atraso", minutos=30, justificada=False)
    occ = sv.store.table("occurrences")
    assert occ.iloc[0].justificativa == "Injustificada"


def test_internet_e_energia_ficam_amarelos_sem_perguntar_justificativa(sv):
    sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 3), "Problema com internet", minutos=45)
    sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 4), "Falta de energia", minutos=45)
    assert set(sv.store.table("occurrences").justificativa) == {"Neutra"}


def test_falta_e_atestado_tem_classificacao_fixa(sv):
    sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 3), "Atestado")
    sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 4), "Falta injustificada")
    sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 5), "Falta justificada")
    assert list(sv.store.table("occurrences").justificativa) == ["Justificada", "Injustificada", "Justificada"]


def test_conflitos_no_mesmo_dia(sv):
    sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 3), "Atestado")
    with pytest.raises(ValidationError, match="Atestado"):
        sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 3), "Atraso", minutos=10, justificada=True)
    sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 4), "Atraso", minutos=30, justificada=True)
    with pytest.raises(ValidationError, match="Já existe 'Atraso'"):
        sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 4), "Atraso", minutos=10, justificada=True)
    with pytest.raises(ValidationError, match="não combina"):
        sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 4), "Falta injustificada")
    with pytest.raises(ValidationError, match="jornada"):
        sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 4), "Saiu mais cedo", minutos=520, justificada=True)


def test_editar_e_excluir_ocorrencia(sv):
    oid = sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 3), "Atraso", minutos=30, justificada=False)
    sv.editar_ocorrencia(TL1, oid, minutos=45, justificada=True, obs="trânsito")
    r = sv.store.table("occurrences").iloc[0]
    assert (r.minutos, r.justificativa, r.obs) == (45, "Justificada", "trânsito")
    with pytest.raises(PermissionDenied):
        sv.excluir_ocorrencia(TL2, oid)
    sv.excluir_ocorrencia(TL1, oid)
    assert sv.store.table("occurrences").empty


# ---------------------------------------------------------------- revisão e fechamento
def test_revisar_pula_fim_de_semana_e_feriado_e_nao_aceita_futuro(sv):
    n = sv.revisar_dias(TL1, 1, D(2026, 3, 9), D(2026, 3, 13))
    assert n == 4                               # 9, 11, 12, 13 (dia 10 é feriado)
    with pytest.raises(ValidationError, match="pendentes"):
        sv.revisar_dias(TL1, 1, D(2026, 3, 9), D(2026, 3, 13))
    with pytest.raises(ValidationError, match="ainda não aconteceram"):
        sv.revisar_dias(TL1, 1, D(2026, 3, 16), D(2026, 3, 20))
    sv.reabrir_dia(TL1, 1, D(2026, 3, 9))
    assert D(2026, 3, 9) not in set(sv.store.table("reviewed_days").data)


def test_fechar_mes_avisa_pendencias_e_permite_editar_depois_com_marca_no_historico(sv):
    sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 3), "Atestado")
    pend = sv.fechar_mes(TL1, 1, 2026, 3)
    assert pend == 9                            # dias úteis de 1 a 13/mar (menos o feriado) sem revisão
    with pytest.raises(ValidationError, match="já está fechado"):
        sv.fechar_mes(TL1, 1, 2026, 3)
    sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 4), "Atestado")      # edição depois do fechamento: permitida
    log = sv.store.table("audit_log")
    ultima = log[log.acao == "lançou ocorrência"].iloc[-1]
    assert ultima.pos_fechamento == 1
    primeira = log[log.acao == "lançou ocorrência"].iloc[0]
    assert primeira.pos_fechamento == 0
    sv.reabrir_mes(TL1, 1, 2026, 3)


def test_historico_registra_quem_e_quando(sv):
    sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 3), "Atestado")
    r = sv.store.table("audit_log").iloc[-1]
    assert r.quem == "tl1@x.com" and "Ana Souza" in r.detalhe and r.quando.startswith("2026-03-13T09:00")


# ---------------------------------------------------------------- férias
def test_ferias_nao_contam_e_nao_aceitam_sobreposicao_nem_conflito(sv):
    sv.lancar_ferias(TL1, ANA, D(2026, 3, 16), D(2026, 3, 20))
    assert sv.calendario().off_reason(ANA, D(2026, 3, 18)) == "Férias"
    with pytest.raises(ValidationError, match="se sobrepõem"):
        sv.lancar_ferias(TL1, ANA, D(2026, 3, 20), D(2026, 3, 27))
    sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 4), "Atestado")
    with pytest.raises(ValidationError, match="Exclua a ocorrência"):
        sv.lancar_ferias(TL1, ANA, D(2026, 3, 2), D(2026, 3, 6))
    with pytest.raises(ValidationError, match="anterior"):
        sv.lancar_ferias(TL1, ANA, D(2026, 3, 27), D(2026, 3, 23))


# ---------------------------------------------------------------- exceções
def test_feriado_geral_so_lider_geral_e_coordenacao(sv):
    with pytest.raises(PermissionDenied):
        sv.adicionar_excecao(TL1, "Recesso", D(2026, 12, 24), D(2026, 12, 31), "Todos", "Recesso de fim de ano")
    eid = sv.adicionar_excecao(JAQUE, "Recesso", D(2026, 12, 24), D(2026, 12, 31), "Todos", "Recesso de fim de ano")
    assert sv.calendario().off_reason(ANA, D(2026, 12, 28)) == "Recesso de fim de ano"
    with pytest.raises(PermissionDenied):
        sv.remover_excecao(TL1, eid)
    sv.remover_excecao(JAQUE, eid)
    assert sv.calendario().off_reason(ANA, D(2026, 12, 28)) is None


def test_tl_lanca_folga_individual_so_da_propria_equipe(sv):
    sv.adicionar_excecao(TL1, "Folga", D(2026, 3, 18), D(2026, 3, 18), "Assistente", "Folga compensada", assistant_id=ANA)
    assert sv.calendario().off_reason(ANA, D(2026, 3, 18)) == "Folga compensada"
    with pytest.raises(PermissionDenied):
        sv.adicionar_excecao(TL1, "Folga", D(2026, 3, 18), D(2026, 3, 18), "Assistente", "x", assistant_id=BIA)


def test_restaurar_feriados_padrao_recria_os_removidos(sv):
    from abs_core.holidays_br import semear_feriados
    semear_feriados(sv.store, 2026)
    e = sv.store.table("exceptions")
    natal = e[e.nome == "Natal"].iloc[0]
    sv.remover_excecao(COORD, int(natal.id))
    assert sv.restaurar_feriados(JAQUE, 2026) == 1
    assert semear_feriados(sv.store, 2026) == 0       # idempotente


# ---------------------------------------------------------------- pessoas
def test_cadastro_valida_e_registra_equipe_inicial(sv):
    with pytest.raises(ValidationError, match="E-mail"):
        sv.cadastrar_assistente(TL1, "Carla Dias", "carla", 1, False, D(2026, 3, 2))
    with pytest.raises(ValidationError, match="Já existe"):
        sv.cadastrar_assistente(TL1, "Outra Ana", "ANA@x.com", 1, False, D(2026, 3, 2))
    with pytest.raises(PermissionDenied):
        sv.cadastrar_assistente(TL1, "Carla Dias", "carla@x.com", 2, False, D(2026, 3, 2))
    cid = sv.cadastrar_assistente(TL1, "Carla Dias", "carla@x.com", 1, True, D(2026, 3, 2))
    assert sv.calendario().team_on(cid, D(2026, 3, 9)) == 1
    assert sv.store.table("assistants").iloc[-1].tipo == "Temporário"


def test_transferencia_so_lider_geral_e_vale_a_partir_da_data(sv):
    with pytest.raises(PermissionDenied):
        sv.transferir_assistente(TL1, ANA, 2, D(2026, 3, 9))
    sv.transferir_assistente(JAQUE, ANA, 2, D(2026, 3, 9))
    cal = sv.calendario()
    assert cal.team_on(ANA, D(2026, 3, 6)) == 1 and cal.team_on(ANA, D(2026, 3, 9)) == 2


def test_pendencias_listam_temporario_sem_fim_e_ocorrencia_inconsistente(sv):
    sv.lancar_ocorrencia(TL1, ANA, D(2026, 3, 4), "Atestado")
    sv.adicionar_excecao(JAQUE, "Recesso", D(2026, 3, 4), D(2026, 3, 4), "Todos", "Recesso novo")  # cobre dia com ocorrência
    p = sv.pendencias()
    assert p["temporarios_sem_fim"] == ["Bia Lima"]
    assert p["ocorrencias_em_dia_sem_trabalho"][0]["motivo"] == "Recesso novo"
