from datetime import date
from decimal import Decimal

import pytest

from ferramentas.gerar_faturas_teste import gerar
from robo.framework.excecoes import BusinessRuleException
from robo.servicos.extrator_pdf import cnpj_valido, extrair_campos, extrair_fatura, validar_fatura


@pytest.mark.parametrize("cnpj,ok", [
    ("33.000.167/0001-01", True),
    ("00000000000191", True),
    ("12.345.678/0001-00", False),
    ("11111111111111", False),
    ("123", False),
])
def test_cnpj_valido(cnpj, ok):
    assert cnpj_valido(cnpj) is ok


def test_extrai_layout_com_variacoes():
    texto = """FATURA
    Nº da Nota: 000123
    CNPJ do emitente: 33.000.167/0001-01
    Vencimento - 05/01/2027
    Total a Pagar R$ 1.234,56"""
    f = extrair_campos(texto)
    assert f.numero_nota == "123"
    assert f.cnpj == "33000167000101"
    assert f.valor_total == Decimal("1234.56")
    assert f.data_vencimento == date(2027, 1, 5)


def test_validacao_lista_todos_os_problemas():
    f = extrair_campos("Nota Nº: 1\nCNPJ: 12.345.678/0001-00\nVencimento: 31/02/2027")
    with pytest.raises(BusinessRuleException) as e:
        validar_fatura(f)
    msg = str(e.value).lower()
    assert "dígito verificador" in msg and "valor total" in msg and "vencimento" in msg


def test_pdfs_gerados(tmp_path):
    arquivos = {a.name: a for a in gerar(tmp_path)}

    f = extrair_fatura(arquivos["fatura_001_petrobras.pdf"])
    assert (f.numero_nota, f.cnpj, f.valor_total) == ("1001", "33000167000101", Decimal("15430.90"))

    with pytest.raises(BusinessRuleException, match="(?i)valor total"):
        extrair_fatura(arquivos["fatura_004_sem_valor.pdf"])
    with pytest.raises(BusinessRuleException, match="dígito verificador"):
        extrair_fatura(arquivos["fatura_005_cnpj_invalido.pdf"])


def test_pdf_corrompido_e_erro_de_negocio(tmp_path):
    ruim = tmp_path / "ruim.pdf"
    ruim.write_bytes(b"isto nao e um pdf")
    with pytest.raises(BusinessRuleException):
        extrair_fatura(ruim)
