"""Constantes e regras de negócio configuráveis."""

JORNADA_MIN_PADRAO = 540  # 08h às 17h = 9h, mesmo divisor usado na planilha em outubro

JUST_J = "Justificada"      # verde
JUST_I = "Injustificada"    # vermelho
JUST_N = "Neutra"           # amarelo: sem classificação (internet/energia, importados sem informação)
JUSTIFICATIVAS = (JUST_J, JUST_I, JUST_N)

# kind "dia": vale 1 dia de ausência. kind "min": vale minutos / jornada.
# just: classificação fixa; None = a TL escolhe Justificada ou Injustificada ao lançar.
TIPOS = {
    "Falta justificada":     {"kind": "dia", "just": JUST_J},
    "Falta injustificada":   {"kind": "dia", "just": JUST_I},
    "Atestado":              {"kind": "dia", "just": JUST_J},
    "Atraso":                {"kind": "min", "just": None},
    "Entrou mais tarde":     {"kind": "min", "just": None},
    "Saiu mais cedo":        {"kind": "min", "just": None},
    "Declaração de horas":   {"kind": "min", "just": JUST_J},
    "Problema com internet": {"kind": "min", "just": JUST_N},
    "Falta de energia":      {"kind": "min", "just": JUST_N},
}

PAPEIS = ("coordenacao", "tl_global", "tl", "assistente")
PAPEIS_GLOBAIS = ("coordenacao", "tl_global")

TIPOS_EXCECAO = ("Feriado", "Recesso", "Folga")
ESCOPOS = ("Todos", "Equipe", "Assistente")
CONTRATOS = ("Fixo", "Temporário")

MESES_PT = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
            "agosto", "setembro", "outubro", "novembro", "dezembro"]
