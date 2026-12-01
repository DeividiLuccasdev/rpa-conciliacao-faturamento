"""Extração de dados da fatura (texto do PDF + Regex) e validações de negócio do documento."""
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from pypdf import PdfReader

from robo.framework.excecoes import BusinessRuleException
from robo.modelos import Fatura

# Padrões tolerantes a variações comuns de layout
RE_CNPJ = re.compile(r"CNPJ\s*(?:do\s+emitente)?\s*[:\-]?\s*(\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2})", re.I)
RE_VALOR = re.compile(r"(?:Valor\s+Total|Total\s+a\s+Pagar|Valor\s+da\s+Nota)\s*(?:\(R\$\))?\s*[:\-]?\s*(?:R\$)?\s*([\d\.]+,\d{2})", re.I)
RE_VENC = re.compile(r"(?:Data\s+de\s+)?Vencimento\s*[:\-]?\s*(\d{2}/\d{2}/\d{4})", re.I)
RE_NOTA = re.compile(r"(?:N[ºo°]?\.?\s*(?:da\s+)?(?:Nota|NF-?e?|Fatura)|(?:Nota|Fatura)\s+N[ºo°]?\.?)\s*[:\-]?\s*(\d{1,12})", re.I)


def ler_texto_pdf(arquivo: Path) -> str:
    try:
        leitor = PdfReader(arquivo)
        return "\n".join(p.extract_text() or "" for p in leitor.pages)
    except Exception as e:
        raise BusinessRuleException(f"PDF ilegível ou corrompido: {e}") from e


def somente_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto)


def cnpj_valido(cnpj: str) -> bool:
    """Valida os dígitos verificadores do CNPJ."""
    c = somente_digitos(cnpj)
    if len(c) != 14 or c == c[0] * 14:
        return False
    def dv(base: str, pesos: list[int]) -> str:
        r = sum(int(d) * p for d, p in zip(base, pesos)) % 11
        return "0" if r < 2 else str(11 - r)
    d1 = dv(c[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    d2 = dv(c[:12] + d1, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return c[-2:] == d1 + d2


def _valor_br(texto: str) -> Decimal | None:
    try:
        return Decimal(texto.replace(".", "").replace(",", "."))
    except InvalidOperation:
        return None


def extrair_campos(texto: str) -> Fatura:
    """Extrai o que encontrar; campos ausentes ficam None (a validação decide)."""
    f = Fatura()
    if m := RE_CNPJ.search(texto):
        f.cnpj = somente_digitos(m.group(1))
    if m := RE_VALOR.search(texto):
        f.valor_total = _valor_br(m.group(1))
    if m := RE_VENC.search(texto):
        try:
            f.data_vencimento = datetime.strptime(m.group(1), "%d/%m/%Y").date()
        except ValueError:
            f.data_vencimento = None
    if m := RE_NOTA.search(texto):
        f.numero_nota = m.group(1).lstrip("0") or "0"
    return f


def validar_fatura(f: Fatura) -> None:
    """Regras de negócio do documento. Lança BusinessRuleException com TODOS os problemas."""
    problemas = []
    if not f.numero_nota:
        problemas.append("número da nota não encontrado")
    if not f.cnpj:
        problemas.append("CNPJ não encontrado")
    elif not cnpj_valido(f.cnpj):
        problemas.append(f"CNPJ {formatar_cnpj(f.cnpj)} com dígito verificador inválido")
    if f.valor_total is None:
        problemas.append("valor total não encontrado")
    elif f.valor_total <= 0:
        problemas.append("valor total deve ser maior que zero")
    if not f.data_vencimento:
        problemas.append("data de vencimento não encontrada ou inválida")
    if problemas:
        texto = "; ".join(problemas)
        raise BusinessRuleException(texto[0].upper() + texto[1:])


def formatar_cnpj(c: str) -> str:
    c = somente_digitos(c)
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}" if len(c) == 14 else c


def extrair_fatura(arquivo: Path) -> Fatura:
    texto = ler_texto_pdf(arquivo)
    if not texto.strip():
        raise BusinessRuleException("PDF sem texto (provavelmente escaneado; precisaria de OCR)")
    fatura = extrair_campos(texto)
    validar_fatura(fatura)
    return fatura
