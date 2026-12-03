"""Cria um banco a partir da planilha real e libera o seu e-mail como coordenação.

Uso:  python importar.py planilha.xlsx abs.db seu.email@empresa.com

A planilha é o .xlsx baixado do Google Sheets. O banco gerado contém dados pessoais: guarde-o com cuidado
e nunca o envie para repositórios (o .gitignore já ignora arquivos .db)."""
import sys

from abs_core import importer
from abs_core.store import Store

if len(sys.argv) != 4:
    sys.exit(__doc__)
planilha, banco, email = sys.argv[1], sys.argv[2], sys.argv[3].strip().lower()
folhas = importer.ler_xlsx(planilha) if planilha.lower().endswith(".xlsx") else importer.ler_dump(planilha)
plano = importer.montar_plano(folhas)
store = Store(banco)
resumo = importer.aplicar_plano(store, plano, por="importação")
store.insert("users", {"email": email, "nome": "Coordenação", "papel": "coordenacao", "team_id": None, "ativo": 1})
print("Importado:", resumo)
print(f"\n{len(plano.avisos)} aviso(s) para conferir:")
for a in plano.avisos:
    print(" -", a)
print(f"\nPara abrir:  ABS_DB_PATH={banco} ABS_DEMO_MODE=1 streamlit run app.py   (no Windows, defina as variáveis antes)")
