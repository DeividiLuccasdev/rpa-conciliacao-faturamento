"""Planilha Excel consolidada com o status de cada fatura."""
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from robo.modelos import Transacao
from robo.servicos.extrator_pdf import formatar_cnpj

CORES = {"Sucesso": "C6EFCE", "Erro de Negócio": "FFEB9C", "Erro de Sistema": "FFC7CE"}
COLUNAS = ["Arquivo", "Origem", "Nº Nota", "CNPJ", "Razão Social", "Situação Cadastral",
           "Valor Total (R$)", "Vencimento", "Status", "Protocolo ERP", "Tentativas", "Mensagem"]


def gerar_relatorio(transacoes: list[Transacao], pasta: Path, prefixo: str) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Faturas"
    ws.append(COLUNAS)
    for t in transacoes:
        f = t.fatura
        ws.append([
            t.arquivo.name, t.origem, f.numero_nota, formatar_cnpj(f.cnpj) if f.cnpj else None,
            f.razao_social, f.situacao_cadastral,
            float(f.valor_total) if f.valor_total is not None else None,
            f.data_vencimento, t.status, t.protocolo_erp, t.tentativas, t.mensagem,
        ])
        cor = CORES.get(t.status)
        if cor:
            ws.cell(ws.max_row, COLUNAS.index("Status") + 1).fill = PatternFill("solid", fgColor=cor)
        ws.cell(ws.max_row, COLUNAS.index("Valor Total (R$)") + 1).number_format = '#,##0.00'
        ws.cell(ws.max_row, COLUNAS.index("Vencimento") + 1).number_format = "DD/MM/YYYY"

    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
        c.alignment = Alignment(horizontal="center")
    larguras = [26, 22, 10, 20, 38, 16, 16, 12, 16, 16, 10, 60]
    for i, w in enumerate(larguras, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    # Aba de resumo
    rs = wb.create_sheet("Resumo")
    resumo = resumir(transacoes)
    rs.append(["Indicador", "Valor"])
    for k, v in resumo.items():
        rs.append([k, v])
    rs["A1"].font = rs["B1"].font = Font(bold=True)
    rs.column_dimensions["A"].width = 34
    rs.column_dimensions["B"].width = 18
    rs.cell(rs.max_row, 2).number_format = '#,##0.00'

    arquivo = pasta / f"{prefixo}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    wb.save(arquivo)
    return arquivo


def resumir(transacoes: list[Transacao]) -> dict:
    ok = [t for t in transacoes if t.status == "Sucesso"]
    return {
        "Total de faturas": len(transacoes),
        "Sucesso": len(ok),
        "Erro de Negócio": sum(t.status == "Erro de Negócio" for t in transacoes),
        "Erro de Sistema": sum(t.status == "Erro de Sistema" for t in transacoes),
        "Valor das faturas com sucesso (R$)": float(sum(t.fatura.valor_total for t in ok)),
    }
