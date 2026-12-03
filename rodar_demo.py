"""Abre o painel com dados FICTÍCIOS para você conhecer as telas.   Uso:  python rodar_demo.py"""
import os
import subprocess
import sys

import seed_demo

banco = "demo.db"
if not os.path.exists(banco):
    seed_demo.criar(banco)
    print("Banco de demonstração criado.")
env = {**os.environ, "ABS_DB_PATH": banco, "ABS_DEMO_MODE": "1"}
print("Abrindo o painel. No menu lateral, use 'Entrar como' para trocar de perfil (coordenação, líder geral, team leader, assistente).")
subprocess.run([sys.executable, "-m", "streamlit", "run", "app.py"], env=env, check=False)
