"""Operações do sistema com permissão, validação e histórico de alterações.
Toda escrita feita pela interface passa por aqui."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

import pandas as pd

from . import calc
from .config import (CONTRATOS, ESCOPOS, JORNADA_MIN_PADRAO, JUST_J, JUST_I, JUSTIFICATIVAS, PAPEIS,
                     PAPEIS_GLOBAIS, TIPOS, TIPOS_EXCECAO)
from .holidays_br import semear_feriados
from .store import Store

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ServiceError(Exception):
    """Erro com mensagem pronta para mostrar ao usuário."""


class ValidationError(ServiceError):
    pass


class PermissionDenied(ServiceError):
    pass


@dataclass(frozen=True)
class Actor:
    email: str
    nome: str
    papel: str
    team_id: int | None = None

    @property
    def global_(self) -> bool:
        return self.papel in PAPEIS_GLOBAIS

    @property
    def pode_ver_abs(self) -> bool:
        return self.papel != "assistente"


def fmt(d: dt.date) -> str:
    return d.strftime("%d/%m/%Y")


class Service:
    def __init__(self, store: Store, hoje=None, agora=None):
        self.store = store
        self._hoje = hoje or dt.date.today
        self._agora = agora or (lambda: dt.datetime.now().replace(microsecond=0))

    # ------------------------------------------------------------ leitura
    def hoje(self) -> dt.date:
        return self._hoje()

    @property
    def jornada(self) -> int:
        return int(self.store.get_setting("jornada_minutos", JORNADA_MIN_PADRAO))

    def calendario(self) -> calc.Calendar:
        s = self.store
        return calc.Calendar(s.table("assistants"), s.table("assistant_teams"),
                             s.table("exceptions"), s.table("vacations"))

    def resolver_ator(self, email: str) -> Actor | None:
        """Descobre o papel de quem entrou. Não cadastrado = sem acesso (None)."""
        email = (email or "").strip().lower()
        if not email:
            return None
        u = self.store.table("users")
        u = u[(u.email.str.lower() == email) & (u.ativo == 1)]
        if len(u):
            r = u.iloc[0]
            return Actor(r.email, r.nome, r.papel, None if pd.isna(r.team_id) else int(r.team_id))
        a = self.store.table("assistants")
        a = a[(a.email.fillna("").str.lower() == email) & (a.ativo == 1)]
        if len(a):
            return Actor(email, a.iloc[0].nome, "assistente", None)
        return None

    # ------------------------------------------------------- permissões
    def _exigir_equipe(self, ator: Actor, team_id: int | None):
        if ator.global_:
            return
        if ator.papel == "tl" and team_id is not None and ator.team_id == team_id:
            return
        raise PermissionDenied("Você não tem permissão para alterar dados desta equipe.")

    def _exigir_global(self, ator: Actor, so_coordenacao: bool = False):
        ok = ator.papel == "coordenacao" if so_coordenacao else ator.global_
        if not ok:
            raise PermissionDenied("Esta ação é restrita à coordenação." if so_coordenacao
                                   else "Esta ação é restrita à coordenação e à líder geral.")

    def _equipe_do_assistente(self, cal: calc.Calendar, aid: int, d: dt.date) -> int:
        if aid not in cal.assist:
            raise ValidationError("Assistente não encontrado.")
        return cal.team_on(aid, d)

    def _mes_fechado(self, team_id, d) -> bool:
        if team_id is None or d is None:
            return False
        c = self.store.table("month_closings")
        return bool(len(c[(c.team_id == team_id) & (c.ano == d.year) & (c.mes == d.month)]))

    def _auditar(self, ator: Actor, acao: str, tabela: str, registro_id, detalhe: str,
                 team_id=None, data_ref=None):
        self.store.insert("audit_log", {
            "quando": self._agora(), "quem": ator.email, "acao": acao, "tabela": tabela,
            "registro_id": registro_id, "detalhe": detalhe, "team_id": team_id, "data_ref": data_ref,
            "pos_fechamento": int(self._mes_fechado(team_id, data_ref)),
        })

    # ------------------------------------------------------- ocorrências
    def _validar_ocorrencia(self, cal, aid, data, tipo, minutos, justificativa, ignorar_id=None):
        if tipo not in TIPOS:
            raise ValidationError("Tipo de ocorrência inválido.")
        cfg = TIPOS[tipo]
        if data > self.hoje():
            raise ValidationError("Não é possível lançar ocorrência em data futura.")
        motivo = cal.off_reason(aid, data)
        if motivo:
            raise ValidationError(f"{fmt(data)} não é dia de trabalho deste assistente ({motivo}).")
        if cfg["kind"] == "min":
            if not minutos or int(minutos) <= 0:
                raise ValidationError("Informe a quantidade de minutos.")
            if int(minutos) > self.jornada:
                raise ValidationError(f"Os minutos não podem passar da jornada ({self.jornada} min).")
        if cfg["just"] is None and justificativa not in (JUST_J, JUST_I):
            raise ValidationError("Informe se foi justificada ou injustificada.")
        occ = self.store.table("occurrences")
        mesmas = occ[(occ.assistant_id == aid) & (occ.data == data)]
        if ignorar_id is not None:
            mesmas = mesmas[mesmas.id != ignorar_id]
        for r in mesmas.itertuples():
            if r.tipo == tipo:
                raise ValidationError(f"Já existe '{tipo}' lançado para este assistente em {fmt(data)}.")
            if TIPOS[r.tipo]["kind"] == "dia" or cfg["kind"] == "dia":
                raise ValidationError(f"Já existe '{r.tipo}' em {fmt(data)}; um dia de ausência não combina com outra ocorrência no mesmo dia.")
        if cfg["kind"] == "min":
            ja = sum(int(r.minutos or 0) for r in mesmas.itertuples())
            if ja + int(minutos) > self.jornada:
                raise ValidationError(f"A soma dos minutos do dia passaria da jornada ({self.jornada} min).")

    def lancar_ocorrencia(self, ator: Actor, assistant_id: int, data: dt.date, tipo: str,
                          minutos: int | None = None, justificada: bool | None = None, obs: str = "") -> int:
        cal = self.calendario()
        self._exigir_equipe(ator, self._equipe_do_assistente(cal, assistant_id, data))
        cfg = TIPOS.get(tipo, {})
        just = cfg.get("just") or (JUST_J if justificada else JUST_I if justificada is False else None)
        self._validar_ocorrencia(cal, assistant_id, data, tipo, minutos, just)
        team = cal.team_on(assistant_id, data)
        with self.store.transaction():
            oid = self.store.insert("occurrences", {
                "assistant_id": assistant_id, "data": data, "tipo": tipo,
                "minutos": int(minutos) if cfg.get("kind") == "min" else None, "justificativa": just,
                "obs": (obs or "").strip()[:300], "criado_por": ator.email, "criado_em": self._agora()})
            self._auditar(ator, "lançou ocorrência", "occurrences", oid,
                          f"{cal.assist[assistant_id].nome}: {tipo} em {fmt(data)}", team, data)
        return oid

    def _ocorrencia(self, oid: int):
        occ = self.store.table("occurrences")
        r = occ[occ.id == oid]
        if r.empty:
            raise ValidationError("Ocorrência não encontrada.")
        return r.iloc[0]

    def editar_ocorrencia(self, ator: Actor, oid: int, minutos: int | None = None,
                          justificada: bool | None = None, obs: str | None = None) -> None:
        r = self._ocorrencia(oid)
        cal = self.calendario()
        team = cal.team_on(int(r.assistant_id), r.data)
        self._exigir_equipe(ator, team)
        cfg = TIPOS[r.tipo]
        mudancas = {}
        if cfg["kind"] == "min" and minutos is not None:
            mudancas["minutos"] = int(minutos)
        if cfg["just"] is None and justificada is not None:
            mudancas["justificativa"] = JUST_J if justificada else JUST_I
        if obs is not None:
            mudancas["obs"] = obs.strip()[:300]
        novo_min = mudancas.get("minutos", r.minutos)
        novo_just = mudancas.get("justificativa", r.justificativa)
        self._validar_ocorrencia(cal, int(r.assistant_id), r.data, r.tipo, novo_min,
                                 novo_just if cfg["just"] is None else cfg["just"], ignorar_id=oid)
        with self.store.transaction():
            self.store.update("occurrences", oid, mudancas)
            self._auditar(ator, "editou ocorrência", "occurrences", oid,
                          f"{cal.assist[int(r.assistant_id)].nome}: {r.tipo} em {fmt(r.data)} ({', '.join(mudancas) or 'sem mudanças'})",
                          team, r.data)

    def excluir_ocorrencia(self, ator: Actor, oid: int) -> None:
        r = self._ocorrencia(oid)
        cal = self.calendario()
        team = cal.team_on(int(r.assistant_id), r.data)
        self._exigir_equipe(ator, team)
        with self.store.transaction():
            self.store.delete("occurrences", oid)
            self._auditar(ator, "excluiu ocorrência", "occurrences", oid,
                          f"{cal.assist[int(r.assistant_id)].nome}: {r.tipo} em {fmt(r.data)}", team, r.data)

    # ----------------------------------------------------- revisão do dia
    def revisar_dias(self, ator: Actor, team_id: int, inicio: dt.date, fim: dt.date | None = None) -> int:
        """Marca como revisados os dias úteis da equipe no intervalo. Devolve quantos dias novos."""
        fim = fim or inicio
        self._exigir_equipe(ator, team_id)
        if fim > self.hoje():
            raise ValidationError("Não é possível revisar dias que ainda não aconteceram.")
        cal = self.calendario()
        rev = self.store.table("reviewed_days")
        feitos = {d for t, d in zip(rev.team_id, rev.data) if int(t) == team_id}
        novos = [d for d in cal.team_workdays(team_id, inicio, fim) if d not in feitos]
        if not novos:
            raise ValidationError("Não há dias úteis pendentes neste intervalo.")
        with self.store.transaction():
            for d in novos:
                self.store.insert("reviewed_days", {"team_id": team_id, "data": d,
                                                    "revisado_por": ator.email, "revisado_em": self._agora()})
                self._auditar(ator, "revisou o dia", "reviewed_days", None, f"Dia {fmt(d)} revisado", team_id, d)
        return len(novos)

    def reabrir_dia(self, ator: Actor, team_id: int, data: dt.date) -> None:
        self._exigir_equipe(ator, team_id)
        rev = self.store.table("reviewed_days")
        r = rev[(rev.team_id == team_id) & (rev.data == data)]
        if r.empty:
            raise ValidationError("Este dia não estava marcado como revisado.")
        with self.store.transaction():
            self.store.delete("reviewed_days", int(r.iloc[0].id))
            self._auditar(ator, "reabriu o dia", "reviewed_days", int(r.iloc[0].id),
                          f"Dia {fmt(data)} voltou a pendente", team_id, data)

    # --------------------------------------------------- fechar o mês
    def fechar_mes(self, ator: Actor, team_id: int, ano: int, mes: int) -> int:
        """Fecha o mês da equipe e devolve quantos dias úteis ainda estavam sem revisão (aviso)."""
        self._exigir_equipe(ator, team_id)
        if self._mes_fechado(team_id, dt.date(ano, mes, 1)):
            raise ValidationError("Este mês já está fechado para a equipe.")
        ini, fim = calc.limites_mes(ano, mes)
        pend = calc.dias_pendentes(self.calendario(), self.store.table("reviewed_days"), team_id, ini, fim, self.hoje())
        with self.store.transaction():
            cid = self.store.insert("month_closings", {"team_id": team_id, "ano": ano, "mes": mes,
                                                       "fechado_por": ator.email, "fechado_em": self._agora()})
            self._auditar(ator, "fechou o mês", "month_closings", cid,
                          f"{mes:02d}/{ano}, {len(pend)} dia(s) sem revisão", team_id, ini)
        return len(pend)

    def reabrir_mes(self, ator: Actor, team_id: int, ano: int, mes: int) -> None:
        self._exigir_equipe(ator, team_id)
        c = self.store.table("month_closings")
        r = c[(c.team_id == team_id) & (c.ano == ano) & (c.mes == mes)]
        if r.empty:
            raise ValidationError("Este mês não está fechado.")
        with self.store.transaction():
            self.store.delete("month_closings", int(r.iloc[0].id))
            self._auditar(ator, "reabriu o mês", "month_closings", int(r.iloc[0].id),
                          f"{mes:02d}/{ano}", team_id, dt.date(ano, mes, 1))

    # ------------------------------------------------------------ férias
    def lancar_ferias(self, ator: Actor, assistant_id: int, inicio: dt.date, fim: dt.date) -> int:
        if fim < inicio:
            raise ValidationError("A data final não pode ser anterior à inicial.")
        cal = self.calendario()
        team = self._equipe_do_assistente(cal, assistant_id, inicio)
        self._exigir_equipe(ator, team)
        v = self.store.table("vacations")
        for r in v[v.assistant_id == assistant_id].itertuples():
            if not (fim < r.data_inicio or inicio > r.data_fim):
                raise ValidationError(f"Já existe férias de {fmt(r.data_inicio)} a {fmt(r.data_fim)} que se sobrepõem.")
        occ = self.store.table("occurrences")
        conflito = occ[(occ.assistant_id == assistant_id) & (occ.data >= inicio) & (occ.data <= fim)]
        if len(conflito):
            r = conflito.iloc[0]
            raise ValidationError(f"Há '{r.tipo}' lançado em {fmt(r.data)}. Exclua a ocorrência antes de lançar as férias.")
        with self.store.transaction():
            vid = self.store.insert("vacations", {"assistant_id": assistant_id, "data_inicio": inicio,
                                                  "data_fim": fim, "criado_por": ator.email})
            self._auditar(ator, "lançou férias", "vacations", vid,
                          f"{cal.assist[assistant_id].nome}: {fmt(inicio)} a {fmt(fim)}", team, inicio)
        return vid

    def excluir_ferias(self, ator: Actor, vid: int) -> None:
        v = self.store.table("vacations")
        r = v[v.id == vid]
        if r.empty:
            raise ValidationError("Férias não encontradas.")
        r = r.iloc[0]
        cal = self.calendario()
        team = cal.team_on(int(r.assistant_id), r.data_inicio)
        self._exigir_equipe(ator, team)
        with self.store.transaction():
            self.store.delete("vacations", vid)
            self._auditar(ator, "excluiu férias", "vacations", vid,
                          f"{cal.assist[int(r.assistant_id)].nome}: {fmt(r.data_inicio)} a {fmt(r.data_fim)}", team, r.data_inicio)

    # -------------------------------------- feriados, recessos e folgas
    def adicionar_excecao(self, ator: Actor, tipo: str, inicio: dt.date, fim: dt.date, escopo: str,
                          descricao: str, team_id: int | None = None, assistant_id: int | None = None) -> int:
        if tipo not in TIPOS_EXCECAO or escopo not in ESCOPOS:
            raise ValidationError("Tipo ou abrangência inválidos.")
        if fim < inicio:
            raise ValidationError("A data final não pode ser anterior à inicial.")
        if not (descricao or "").strip():
            raise ValidationError("Informe uma descrição.")
        cal = self.calendario()
        if escopo == "Todos":
            self._exigir_global(ator)
            team_id = assistant_id = None
        elif escopo == "Equipe":
            if team_id is None:
                raise ValidationError("Escolha a equipe.")
            self._exigir_equipe(ator, team_id)
            assistant_id = None
        else:
            if assistant_id is None:
                raise ValidationError("Escolha o assistente.")
            team_id = self._equipe_do_assistente(cal, assistant_id, inicio)
            self._exigir_equipe(ator, team_id)
        with self.store.transaction():
            eid = self.store.insert("exceptions", {
                "tipo": tipo, "nome": descricao.strip()[:120], "data_inicio": inicio, "data_fim": fim,
                "escopo": escopo, "team_id": team_id, "assistant_id": assistant_id, "padrao": 0,
                "criado_por": ator.email})
            self._auditar(ator, f"incluiu {tipo.lower()}", "exceptions", eid,
                          f"{descricao.strip()} ({fmt(inicio)} a {fmt(fim)}, {escopo})", team_id, inicio)
        return eid

    def remover_excecao(self, ator: Actor, eid: int) -> None:
        e = self.store.table("exceptions")
        r = e[e.id == eid]
        if r.empty:
            raise ValidationError("Registro não encontrado.")
        r = r.iloc[0]
        if r.escopo == "Todos":
            self._exigir_global(ator)
        else:
            team = None if pd.isna(r.team_id) else int(r.team_id)
            self._exigir_equipe(ator, team)
        with self.store.transaction():
            self.store.delete("exceptions", eid)
            self._auditar(ator, f"removeu {r.tipo.lower()}", "exceptions", eid,
                          f"{r['nome']} ({fmt(r.data_inicio)} a {fmt(r.data_fim)})",
                          None if pd.isna(r.team_id) else int(r.team_id), r.data_inicio)

    def restaurar_feriados(self, ator: Actor, ano: int) -> int:
        self._exigir_global(ator)
        with self.store.transaction():
            n = semear_feriados(self.store, ano, ator.email)
            self._auditar(ator, "restaurou feriados padrão", "exceptions", None, f"{ano}: {n} feriado(s) recriado(s)")
        return n

    # ------------------------------------------------------------ pessoas
    def cadastrar_assistente(self, ator: Actor, nome: str, email: str, team_id: int, temporario: bool,
                             data_entrada: dt.date, data_saida: dt.date | None = None) -> int:
        self._exigir_equipe(ator, team_id)
        nome, email = (nome or "").strip(), (email or "").strip().lower()
        if len(nome) < 3:
            raise ValidationError("Informe o nome completo.")
        if email and not EMAIL_RE.match(email):
            raise ValidationError("E-mail inválido.")
        if data_saida and data_saida < data_entrada:
            raise ValidationError("A data de saída não pode ser anterior à de entrada.")
        a = self.store.table("assistants")
        if email and (a.email.fillna("").str.lower() == email).any():
            raise ValidationError("Já existe um assistente com este e-mail.")
        with self.store.transaction():
            aid = self.store.insert("assistants", {
                "nome": nome, "email": email or None, "tipo": CONTRATOS[1] if temporario else CONTRATOS[0],
                "data_entrada": data_entrada, "data_saida": data_saida, "ativo": 1})
            self.store.insert("assistant_teams", {"assistant_id": aid, "team_id": team_id, "data_inicio": data_entrada})
            self._auditar(ator, "cadastrou assistente", "assistants", aid,
                          f"{nome} ({'temporário' if temporario else 'fixo'})", team_id, data_entrada)
        return aid

    def definir_saida(self, ator: Actor, assistant_id: int, data_saida: dt.date | None) -> None:
        cal = self.calendario()
        team = self._equipe_do_assistente(cal, assistant_id, self.hoje())
        self._exigir_equipe(ator, team)
        a = cal.assist[assistant_id]
        if data_saida and a.data_entrada and data_saida < a.data_entrada:
            raise ValidationError("A data de saída não pode ser anterior à de entrada.")
        with self.store.transaction():
            self.store.update("assistants", assistant_id, {"data_saida": data_saida, "ativo": 0 if (data_saida and data_saida < self.hoje()) else 1})
            self._auditar(ator, "definiu data de saída", "assistants", assistant_id,
                          f"{a.nome}: {fmt(data_saida) if data_saida else 'sem data'}", team, data_saida or self.hoje())

    def transferir_assistente(self, ator: Actor, assistant_id: int, nova_equipe: int, a_partir_de: dt.date) -> None:
        self._exigir_global(ator)
        cal = self.calendario()
        atual = self._equipe_do_assistente(cal, assistant_id, a_partir_de)
        if atual == nova_equipe:
            raise ValidationError("O assistente já está nesta equipe.")
        with self.store.transaction():
            self.store.insert("assistant_teams", {"assistant_id": assistant_id, "team_id": nova_equipe, "data_inicio": a_partir_de})
            self._auditar(ator, "transferiu de equipe", "assistant_teams", None,
                          f"{cal.assist[assistant_id].nome} a partir de {fmt(a_partir_de)}", nova_equipe, a_partir_de)

    # ------------------------------------------------- usuários e ajustes
    def salvar_usuario(self, ator: Actor, email: str, nome: str, papel: str, team_id: int | None = None) -> int:
        self._exigir_global(ator, so_coordenacao=True)
        email = (email or "").strip().lower()
        if not EMAIL_RE.match(email):
            raise ValidationError("E-mail inválido.")
        if papel not in PAPEIS or papel == "assistente":
            raise ValidationError("Papel inválido. Assistentes entram pelo cadastro de assistentes.")
        if papel == "tl" and team_id is None:
            raise ValidationError("Escolha a equipe da líder.")
        u = self.store.table("users")
        existente = u[u.email.str.lower() == email]
        dados = {"email": email, "nome": (nome or "").strip() or email, "papel": papel,
                 "team_id": team_id if papel == "tl" else None, "ativo": 1}
        with self.store.transaction():
            if len(existente):
                uid = int(existente.iloc[0].id)
                self.store.update("users", uid, {k: v for k, v in dados.items() if k != "email"})
            else:
                uid = self.store.insert("users", dados)
            self._auditar(ator, "salvou usuário", "users", uid, f"{email} como {papel}")
        return uid

    def definir_usuario_ativo(self, ator: Actor, email: str, ativo: bool) -> None:
        self._exigir_global(ator, so_coordenacao=True)
        email = (email or "").strip().lower()
        if email == ator.email.strip().lower() and not ativo:
            raise ValidationError("Você não pode desativar o seu próprio acesso.")
        u = self.store.table("users")
        r = u[u.email.str.lower() == email]
        if r.empty:
            raise ValidationError("Usuário não encontrado.")
        with self.store.transaction():
            self.store.update("users", int(r.iloc[0].id), {"ativo": int(ativo)})
            self._auditar(ator, "ativou usuário" if ativo else "desativou usuário", "users", int(r.iloc[0].id), email)

    def definir_jornada(self, ator: Actor, minutos: int) -> None:
        self._exigir_global(ator, so_coordenacao=True)
        if not 60 <= int(minutos) <= 720:
            raise ValidationError("A jornada deve ficar entre 60 e 720 minutos.")
        with self.store.transaction():
            self.store.set_setting("jornada_minutos", int(minutos))
            self._auditar(ator, "alterou a jornada", "settings", None, f"{int(minutos)} minutos")

    # -------------------------------------------------------- pendências
    def pendencias(self) -> dict:
        """Itens que precisam de atenção para os números ficarem confiáveis."""
        a = self.store.table("assistants")
        a = a[a.ativo == 1]
        occ = self.store.table("occurrences")
        cal = self.calendario()
        incons = []
        for r in occ.itertuples():
            motivo = cal.off_reason(int(r.assistant_id), r.data)
            if motivo:
                incons.append({"id": r.id, "assistente": cal.assist[int(r.assistant_id)].nome,
                               "data": r.data, "tipo": r.tipo, "motivo": motivo})
        return {
            "temporarios_sem_fim": a[(a.tipo == "Temporário") & a.data_saida.isna()].nome.tolist(),
            "sem_email": a[a.email.isna()].nome.tolist(),
            "ocorrencias_sem_minutos": occ[(occ.minutos.fillna(0) == 0) & occ.tipo.map(lambda t: TIPOS[t]["kind"] == "min")]["id"].tolist(),
            "ocorrencias_em_dia_sem_trabalho": incons,
        }
