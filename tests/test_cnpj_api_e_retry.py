import logging

import pytest
import requests

from robo.framework.excecoes import BusinessRuleException, SystemException
from robo.framework.retry import com_retry
from robo.servicos.cnpj_api import ConsultaCNPJ

logging.getLogger("robo").addHandler(logging.NullHandler())


class Resp:
    def __init__(self, status, dados=None):
        self.status_code, self._dados = status, dados or {}

    def json(self):
        return self._dados


class SessaoFalsa:
    """Responde em sequência; uma Exception na lista é lançada (falha de rede)."""
    def __init__(self, respostas):
        self.respostas, self.urls, self.headers = list(respostas), [], {}

    def get(self, url, timeout):
        self.urls.append(url)
        r = self.respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


PROV = ["https://brasilapi/{cnpj}", "https://receitaws/{cnpj}"]


def api(respostas):
    return ConsultaCNPJ(PROV, 5, ["ATIVA"], sessao=SessaoFalsa(respostas))


def test_empresa_ativa_brasilapi():
    c = api([Resp(200, {"razao_social": "PETROLEO BRASILEIRO S A", "descricao_situacao_cadastral": "ATIVA"})])
    assert c.validar("33000167000101")["razao_social"] == "PETROLEO BRASILEIRO S A"


def test_cai_para_receitaws_quando_brasilapi_falha():
    c = api([requests.ConnectionError("fora"), Resp(200, {"nome": "EMPRESA X", "situacao": "ATIVA"})])
    assert c.consultar("33000167000101")["razao_social"] == "EMPRESA X"
    assert len(c.sessao.urls) == 2


def test_empresa_baixada_e_erro_de_negocio():
    c = api([Resp(200, {"razao_social": "EMPRESA Y", "descricao_situacao_cadastral": "BAIXADA"})])
    with pytest.raises(BusinessRuleException, match="BAIXADA"):
        c.validar("33000167000101")


def test_cnpj_inexistente_e_erro_de_negocio():
    with pytest.raises(BusinessRuleException, match="não encontrado"):
        api([Resp(404)]).consultar("11444777000161")


def test_todas_apis_fora_e_erro_de_sistema():
    with pytest.raises(SystemException):
        api([Resp(503), Resp(429)]).consultar("33000167000101")


def test_retry_repete_erro_de_sistema_e_desiste():
    chamadas, recuperacoes, contador = [], [], [0]

    def falha():
        chamadas.append(1)
        raise TimeoutError("site lento")

    with pytest.raises(SystemException, match="3 tentativas"):
        com_retry(falha, "Teste", 3, 0, ao_falhar=lambda: recuperacoes.append(1), contador=contador)
    assert len(chamadas) == 3 and len(recuperacoes) == 2 and contador[0] == 3


def test_retry_recupera_na_segunda():
    respostas = iter([TimeoutError("lento"), "ok"])

    def acao():
        r = next(respostas)
        if isinstance(r, Exception):
            raise r
        return r

    assert com_retry(acao, "Teste", 3, 0) == "ok"


def test_retry_nao_repete_erro_de_negocio():
    chamadas = []

    def negocio():
        chamadas.append(1)
        raise BusinessRuleException("CNPJ inativo")

    with pytest.raises(BusinessRuleException):
        com_retry(negocio, "Teste", 3, 0)
    assert len(chamadas) == 1
