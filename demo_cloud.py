"""Ponto de entrada para publicar a DEMONSTRAÇÃO no Streamlit Community Cloud (só dados fictícios).

No Streamlit Cloud, escolha este arquivo como "Main file path". Não precisa de segredos nem de login:
o painel abre em modo demonstração, com o menu "Entrar como" para trocar de perfil.
O banco é criado sozinho na primeira abertura (e recriado quando o app reinicia)."""
import os
import runpy
from pathlib import Path

AQUI = Path(__file__).resolve().parent
os.environ.setdefault("ABS_DEMO_MODE", "1")
os.environ.setdefault("ABS_DB_PATH", str(AQUI / "demo.db"))

if not Path(os.environ["ABS_DB_PATH"]).exists():
    import seed_demo
    seed_demo.criar(os.environ["ABS_DB_PATH"])

runpy.run_path(str(AQUI / "app.py"), run_name="__main__")
