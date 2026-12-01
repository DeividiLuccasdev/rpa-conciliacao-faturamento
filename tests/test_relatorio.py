from datetime import date
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook

from robo.modelos import Fatura, Transacao
from robo.servicos.relatorio_excel import gerar_relatorio


def test_relatorio_tem_status_e_resumo(tmp_path):
    ok = Transacao(Path("a.pdf"), fatura=Fatura("1", "33000167000101", Decimal("10.50"), date(2027, 1, 1), "PETROBRAS"),
                   status="Sucesso", protocolo_erp="CP-000001", tentativas=1)
    erro = Transacao(Path("b.pdf"), status="Erro de Negócio", mensagem="Valor total não encontrado")

    arquivo = gerar_relatorio([ok, erro], tmp_path, "rel")
    wb = load_workbook(arquivo)

    linhas = list(wb["Faturas"].iter_rows(min_row=2, values_only=True))
    assert linhas[0][3] == "33.000.167/0001-01" and linhas[0][8] == "Sucesso" and linhas[0][9] == "CP-000001"
    assert linhas[1][8] == "Erro de Negócio"

    resumo = dict(wb["Resumo"].iter_rows(min_row=2, values_only=True))
    assert resumo["Total de faturas"] == 2 and resumo["Sucesso"] == 1
    assert resumo["Valor das faturas com sucesso (R$)"] == 10.5
