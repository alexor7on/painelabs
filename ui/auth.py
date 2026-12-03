"""Quem entrou? Em produção: e-mail do login Google. Em demonstração: seletor (só com ABS_DEMO_MODE=1)."""
import streamlit as st

from abs_core.config import PAPEIS
from ui.common import cfg

ROTULO_PAPEL = {"coordenacao": "Coordenação", "tl_global": "Líder geral", "tl": "Team leader", "assistente": "Assistente"}


def _email_do_login() -> str | None:
    try:
        u = getattr(st, "user", None)
        e = getattr(u, "email", None) if u is not None else None
        if e:
            return str(e)
    except Exception:
        pass
    try:  # versões antigas e apps privados do Community Cloud
        e = getattr(getattr(st, "experimental_user", None), "email", None)
        if e:
            return str(e)
    except Exception:
        pass
    return None


def _tela_bloqueio(titulo: str, texto: str, botao_login: bool = False):
    st.markdown(f"## {titulo}")
    st.write(texto)
    if botao_login and st.button("Entrar com Google", type="primary", key="btn_login"):
        st.login()
    st.stop()


def _login_configurado() -> bool:
    try:
        return "auth" in st.secrets
    except Exception:
        return False


def identificar(sv):
    """Devolve o Actor de quem está usando, ou interrompe a página com uma explicação."""
    email = _email_do_login()
    if email is None and cfg("ABS_DEMO_MODE") == "1":
        email = _escolher_demo(sv)
    if email is None:
        if _login_configurado():
            _tela_bloqueio("Painel de ABS", "Entre com a sua conta Google corporativa para continuar.", botao_login=True)
        _tela_bloqueio("Acesso não configurado",
                       "O login ainda não foi configurado neste ambiente. Peça à coordenação para concluir a configuração.")
    _primeiro_acesso(sv, email)
    ator = sv.resolver_ator(email)
    if ator is None:
        _tela_bloqueio("Sem acesso", f"O e-mail {email} não está cadastrado neste painel. Peça à coordenação para liberar o seu acesso.")
    return ator


def _primeiro_acesso(sv, email: str) -> None:
    """Banco sem usuários: só o e-mail definido em ABS_BOOTSTRAP_ADMIN_EMAIL vira coordenação."""
    admin = (cfg("ABS_BOOTSTRAP_ADMIN_EMAIL") or "").strip().lower()
    if admin and email.strip().lower() == admin and sv.store.table("users").empty:
        sv.store.insert("users", {"email": admin, "nome": "Coordenação", "papel": "coordenacao", "team_id": None, "ativo": 1})


def _escolher_demo(sv):
    st.sidebar.warning("Modo demonstração: qualquer pessoa pode escolher um perfil. Não use com dados reais.")
    u = sv.store.table("users")
    a = sv.store.table("assistants")
    opcoes = {f"{r.nome} ({ROTULO_PAPEL[r.papel]})": r.email for r in u.itertuples() if r.ativo == 1}
    if len(a):
        r = a.dropna(subset=["email"]).iloc[0] if a.email.notna().any() else None
        if r is not None:
            opcoes[f"{r.nome} (Assistente)"] = r.email
    if not opcoes:
        return None
    escolha = st.sidebar.selectbox("Entrar como", list(opcoes), key="demo_perfil")
    return opcoes[escolha]


def barra_lateral(ator) -> None:
    with st.sidebar:
        st.markdown(f"**{ator.nome}**  \n{ROTULO_PAPEL.get(ator.papel, ator.papel)}")
        if _email_do_login() and _login_configurado() and st.button("Sair", key="btn_sair"):
            st.logout()
