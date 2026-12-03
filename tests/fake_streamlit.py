"""Streamlit de mentira para testar a LÓGICA das telas sem o Streamlit instalado.
Não valida o visual nem se uma chamada existe de verdade na biblioteca real."""
import sys
import types
from types import SimpleNamespace
from unittest.mock import MagicMock

import pandas as pd


class StopApp(Exception):
    pass


class RerunApp(Exception):
    pass


class State(dict):
    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError:
            raise AttributeError(k)

    def __setattr__(self, k, v):
        self[k] = v


class Container:
    """Coluna, aba, expander, sidebar: repassa qualquer widget para o módulo."""

    def __init__(self, fake):
        self._fake = fake

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __getattr__(self, name):
        return getattr(self._fake, name)


class FakeStreamlit(types.ModuleType):
    def __init__(self):
        super().__init__("streamlit")
        self.reset()

    def reset(self):
        self.session_state = State()
        self.secrets = {}
        self.values = {}
        self.pressed = set()
        self.out = []
        self.html = []   # só o que foi enviado com unsafe_allow_html=True (onde o escape importa)
        self.toasts = []
        self._memo = {}
        self.sidebar = Container(self)
        self.user = SimpleNamespace(email=None)
        self.experimental_user = SimpleNamespace(email=None)

    # --- saída de texto -------------------------------------------------
    def _say(self, *a, **k):
        self.out.append(" ".join(str(x) for x in a if isinstance(x, (str, int, float))))

    write = caption = title = header = subheader = info = warning = error = success = _say

    def markdown(self, body, unsafe_allow_html=False, **k):
        self.out.append(str(body))
        if unsafe_allow_html:
            self.html.append(str(body))

    def toast(self, msg, **k):
        self.toasts.append(msg)

    def dataframe(self, data, **k):
        df = data if isinstance(data, pd.DataFrame) else pd.DataFrame(data)
        self.out.append(df.to_string())

    def download_button(self, label, data=None, **k):
        self.out.append(f"[download] {label} ({len(data or b'')} bytes)")
        return False

    # --- layout ---------------------------------------------------------
    def columns(self, spec, **k):
        n = spec if isinstance(spec, int) else len(spec)
        return [Container(self) for _ in range(n)]

    def tabs(self, labels):
        return [Container(self) for _ in labels]

    def expander(self, *a, **k):
        return Container(self)

    def form(self, *a, **k):
        return Container(self)

    def spinner(self, *a, **k):
        return Container(self)

    # --- widgets --------------------------------------------------------
    def selectbox(self, label, options, index=0, format_func=str, key=None, **k):
        opts = list(options)
        for o in opts:
            format_func(o)
        if key in self.values:
            return self.values[key]
        return None if index is None or not opts else opts[index]

    def multiselect(self, label, options, default=None, format_func=str, key=None, **k):
        for o in list(options):
            format_func(o)
        return self.values.get(key, default or [])

    def radio(self, label, options, index=0, key=None, **k):
        opts = list(options)
        if key in self.values:
            return self.values[key]
        return None if index is None else opts[index]

    def text_input(self, label, value="", key=None, **k):
        return self.values.get(key, value)

    def date_input(self, label, value=None, key=None, **k):
        return self.values.get(key, value)

    def number_input(self, label, min_value=None, max_value=None, value=None, key=None, **k):
        return self.values.get(key, value if value is not None else min_value)

    def checkbox(self, label, value=False, key=None, **k):
        return self.values.get(key, value)

    toggle = checkbox

    def button(self, label, key=None, disabled=False, **k):
        return (not disabled) and (key in self.pressed)

    def file_uploader(self, label, key=None, **k):
        return self.values.get(key)

    # --- app ------------------------------------------------------------
    def set_page_config(self, **k):
        pass

    def stop(self):
        raise StopApp()

    def rerun(self):
        raise RerunApp()

    def Page(self, func, title=None, **k):
        return SimpleNamespace(func=func, title=title)

    def navigation(self, paginas, **k):
        fake = self

        class Nav:
            def run(self_inner):
                fake.paginas_rodadas = []
                for p in paginas:
                    fake.paginas_rodadas.append(p.title)
                    try:
                        p.func()
                    except RerunApp:
                        pass
        return Nav()

    def cache_resource(self, func=None, **k):
        def deco(f):
            def wrapper(*a, **kw):
                if f not in self._memo:
                    self._memo[f] = f(*a, **kw)
                return self._memo[f]
            wrapper.__wrapped__ = f
            return wrapper
        return deco(func) if callable(func) else deco

    cache_data = cache_resource

    def __getattr__(self, name):  # qualquer outro recurso (column_config, login, plotly_chart...)
        m = MagicMock(name=name)
        object.__setattr__(self, name, m)
        return m


def instalar() -> FakeStreamlit:
    fake = FakeStreamlit()
    sys.modules["streamlit"] = fake
    for nome in ("plotly", "plotly.graph_objects"):
        sys.modules.setdefault(nome, MagicMock())
    return fake
