# Painel de ABS

Núcleo do painel de absenteísmo (fase 1). A interface Streamlit é a próxima etapa.

## O que já está pronto e testado (43 testes)
- `abs_core/calc.py`: ABS em dias, intrajornada em minutos e ABS total, com verde (justificado),
  amarelo (sem classificação) e vermelho (injustificado). Por assistente, equipe e operação, em
  Geral / Fixos / Temporários. Soma numeradores e denominadores; não faz média de percentuais.
- `abs_core/services.py`: lançamentos, revisão do dia, fechamento do mês, férias, feriados e recessos,
  cadastro e transferência de assistentes, usuários. Cada ação confere permissão, valida e grava histórico.
- `abs_core/store.py`: banco SQLite. Interface pequena, pensada para trocar por Google Sheets.
- `abs_core/importer.py`: importa o histórico da planilha atual (arquivo .xlsx exportado do Google Sheets).

## Regras decididas
- Jornada: 540 min (08h–17h), ajustável pela coordenação. ABS % = dias de ausência ÷ dias previstos.
- Dia previsto = segunda a sexta, fora de feriado, recesso, folga, férias e fora do contrato.
- Só dias revisados pela equipe entram na conta (modo provisório disponível).
- Falta justificada, injustificada e atestado = 1 dia. Atraso, entrou mais tarde, saiu mais cedo,
  declaração de horas, internet e energia = minutos ÷ jornada. Internet e energia ficam amarelos.
- Mês fechado continua editável; a alteração fica marcada no histórico.
- Assistentes não têm acesso a nenhum dado de ABS.

## Rodar os testes
    pip install -r requirements.txt
    python -m pytest -q tests

## Dados de demonstração (fictícios)
    python seed_demo.py demo.db

## Segurança
- Nenhum dado real no repositório. Credenciais ficam em `.streamlit/secrets.toml` (ignorado pelo git) ou no
  cofre de segredos da hospedagem.
- Guardar só tipo e data da ocorrência (sem CID nem anexo de atestado).
