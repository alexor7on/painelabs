"""Armazenamento. SQLite hoje; a interface (table/insert/update/delete/transaction)
é pequena de propósito, para trocar por Google Sheets depois sem mexer nas regras."""
from __future__ import annotations

import contextlib
import datetime as dt
import sqlite3
import threading

import pandas as pd

SCHEMA = {
    "teams": "id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL UNIQUE, ativo INTEGER NOT NULL DEFAULT 1",
    "users": ("id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL UNIQUE, nome TEXT NOT NULL, "
              "papel TEXT NOT NULL, team_id INTEGER, ativo INTEGER NOT NULL DEFAULT 1"),
    "assistants": ("id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, email TEXT, tipo TEXT NOT NULL, "
                   "data_entrada TEXT, data_saida TEXT, ativo INTEGER NOT NULL DEFAULT 1"),
    "assistant_teams": "id INTEGER PRIMARY KEY AUTOINCREMENT, assistant_id INTEGER NOT NULL, team_id INTEGER NOT NULL, data_inicio TEXT NOT NULL",
    "occurrences": ("id INTEGER PRIMARY KEY AUTOINCREMENT, assistant_id INTEGER NOT NULL, data TEXT NOT NULL, "
                    "tipo TEXT NOT NULL, minutos INTEGER, justificativa TEXT NOT NULL, obs TEXT, "
                    "criado_por TEXT, criado_em TEXT"),
    "reviewed_days": ("id INTEGER PRIMARY KEY AUTOINCREMENT, team_id INTEGER NOT NULL, data TEXT NOT NULL, "
                      "revisado_por TEXT, revisado_em TEXT, UNIQUE(team_id, data)"),
    "exceptions": ("id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT NOT NULL, nome TEXT, data_inicio TEXT NOT NULL, "
                   "data_fim TEXT NOT NULL, escopo TEXT NOT NULL, team_id INTEGER, assistant_id INTEGER, "
                   "padrao INTEGER NOT NULL DEFAULT 0, criado_por TEXT"),
    "vacations": ("id INTEGER PRIMARY KEY AUTOINCREMENT, assistant_id INTEGER NOT NULL, data_inicio TEXT NOT NULL, "
                  "data_fim TEXT NOT NULL, criado_por TEXT"),
    "month_closings": ("id INTEGER PRIMARY KEY AUTOINCREMENT, team_id INTEGER NOT NULL, ano INTEGER NOT NULL, "
                       "mes INTEGER NOT NULL, fechado_por TEXT, fechado_em TEXT, UNIQUE(team_id, ano, mes)"),
    "audit_log": ("id INTEGER PRIMARY KEY AUTOINCREMENT, quando TEXT NOT NULL, quem TEXT NOT NULL, acao TEXT NOT NULL, "
                  "tabela TEXT, registro_id INTEGER, detalhe TEXT, team_id INTEGER, data_ref TEXT, "
                  "pos_fechamento INTEGER NOT NULL DEFAULT 0"),
    "settings": "id INTEGER PRIMARY KEY AUTOINCREMENT, chave TEXT NOT NULL UNIQUE, valor TEXT",
}

DATE_COLS = {"data", "data_entrada", "data_saida", "data_inicio", "data_fim", "data_ref"}


def _to_db(v):
    if isinstance(v, dt.datetime):
        return v.isoformat(timespec="seconds")
    if isinstance(v, dt.date):
        return v.isoformat()
    if isinstance(v, bool):
        return int(v)
    return v


class Store:
    def __init__(self, path: str = ":memory:"):
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._depth = 0
        with self._lock:
            for name, ddl in SCHEMA.items():
                self._conn.execute(f"CREATE TABLE IF NOT EXISTS {name} ({ddl})")
            self._conn.commit()

    # -- infraestrutura -------------------------------------------------
    @staticmethod
    def _check(table: str, cols=()):
        if table not in SCHEMA:
            raise ValueError(f"tabela desconhecida: {table}")
        validas = {c.split()[0] for c in SCHEMA[table].split(", ")}
        for c in cols:
            if c not in validas:
                raise ValueError(f"coluna desconhecida em {table}: {c}")

    @contextlib.contextmanager
    def transaction(self):
        """Tudo ou nada: se algo falhar dentro do bloco, nada é gravado."""
        with self._lock:
            self._depth += 1
            try:
                yield
                if self._depth == 1:
                    self._conn.commit()
            except BaseException:
                if self._depth == 1:
                    self._conn.rollback()
                raise
            finally:
                self._depth -= 1

    def _commit(self):
        if self._depth == 0:
            self._conn.commit()

    # -- operações ------------------------------------------------------
    def table(self, name: str) -> pd.DataFrame:
        self._check(name)
        with self._lock:
            cur = self._conn.execute(f"SELECT * FROM {name} ORDER BY id")
            cols = [c[0] for c in cur.description]
            rows = [tuple(r) for r in cur.fetchall()]
        df = pd.DataFrame(rows, columns=cols, dtype=object)
        for c in cols:
            if c in DATE_COLS:
                df[c] = [dt.date.fromisoformat(v[:10]) if isinstance(v, str) and v else None for v in df[c]]
        return df

    def insert(self, name: str, row: dict) -> int:
        self._check(name, row.keys())
        cols = list(row)
        sql = f"INSERT INTO {name} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
        with self._lock:
            cur = self._conn.execute(sql, [_to_db(row[c]) for c in cols])
            self._commit()
            return int(cur.lastrowid)

    def update(self, name: str, id_: int, changes: dict) -> None:
        self._check(name, changes.keys())
        sets = ", ".join(f"{c} = ?" for c in changes)
        with self._lock:
            self._conn.execute(f"UPDATE {name} SET {sets} WHERE id = ?", [*map(_to_db, changes.values()), id_])
            self._commit()

    def delete(self, name: str, id_: int) -> None:
        self._check(name)
        with self._lock:
            self._conn.execute(f"DELETE FROM {name} WHERE id = ?", [id_])
            self._commit()

    def get_setting(self, chave: str, default=None):
        with self._lock:
            r = self._conn.execute("SELECT valor FROM settings WHERE chave = ?", [chave]).fetchone()
        return r["valor"] if r else default

    def set_setting(self, chave: str, valor) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO settings (chave, valor) VALUES (?, ?) "
                "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor", [chave, str(valor)])
            self._commit()
