"""Gera faturas em PDF para testar o robô, incluindo casos de erro de propósito.

Uso:  python ferramentas/gerar_faturas_teste.py [pasta_destino]
Padrão: dados/entrada
"""
import sys
from datetime import date, timedelta
from pathlib import Path

from fpdf import FPDF

RAIZ = Path(__file__).resolve().parents[1]

# CNPJs públicos de empresas grandes (dados da Receita, abertos por lei)
CASOS = [
    # arquivo, nota, cnpj, valor, dias p/ vencer, observação
    ("fatura_001_petrobras.pdf", "1001", "33.000.167/0001-01", "15.430,90", 15, "caminho feliz"),
    ("fatura_002_banco_brasil.pdf", "2087", "00.000.000/0001-91", "2.150,00", 20, "caminho feliz"),
    ("fatura_003_magalu.pdf", "553", "47.960.950/0001-21", "899,99", 30, "caminho feliz"),
    ("fatura_004_sem_valor.pdf", "4410", "33.000.167/0001-01", None, 10, "negócio: sem valor"),
    ("fatura_005_cnpj_invalido.pdf", "7781", "12.345.678/0001-00", "1.000,00", 10, "negócio: DV inválido"),
    ("fatura_006_cnpj_inapto.pdf", "9901", "11.444.777/0001-61", "450,00", 10, "negócio: empresa INAPTA na Receita"),
    ("fatura_007_duplicada.pdf", "1001", "33.000.167/0001-01", "15.430,90", 15, "negócio: fornecedor reenviou a nota 1001"),
]


def gerar(destino: Path) -> list[Path]:
    destino.mkdir(parents=True, exist_ok=True)
    arquivos = []
    for nome, nota, cnpj, valor, dias, _obs in CASOS:
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 16)
        pdf.cell(0, 10, "FATURA DE SERVICOS", new_x="LMARGIN", new_y="NEXT", align="C")
        pdf.set_font("Helvetica", size=11)
        pdf.ln(4)
        linhas = [
            f"Nota Nº: {nota}",
            "Emitente: Fornecedor de Teste",
            f"CNPJ: {cnpj}",
            f"Data de Emissão: {date.today():%d/%m/%Y}",
            f"Data de Vencimento: {date.today() + timedelta(days=dias):%d/%m/%Y}",
            "",
            "Descrição: Prestação de serviços de manutenção - documento fictício para teste de RPA",
            "",
        ]
        if valor:
            linhas.append(f"Valor Total: R$ {valor}")
        # Cada arquivo é um documento distinto (conteúdo e hash próprios), como na vida real
        linhas += ["", f"Documento: {nome.removesuffix('.pdf')}"]
        for linha in linhas:
            pdf.cell(0, 8, linha, new_x="LMARGIN", new_y="NEXT")
        arquivo = destino / nome
        pdf.output(str(arquivo))
        arquivos.append(arquivo)
    return arquivos


if __name__ == "__main__":
    destino = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "dados" / "entrada"
    for a in gerar(destino):
        print(f"gerado: {a}")
