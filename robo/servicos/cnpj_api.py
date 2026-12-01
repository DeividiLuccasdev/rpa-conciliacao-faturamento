"""Validação e enriquecimento do CNPJ em APIs públicas (BrasilAPI, com ReceitaWS de reserva)."""
import requests

from robo.framework.excecoes import BusinessRuleException, SystemException


class ConsultaCNPJ:
    def __init__(self, provedores: list[str], timeout: int, situacoes_aceitas: list[str],
                 sessao: requests.Session | None = None):
        self.provedores = provedores
        self.timeout = timeout
        self.situacoes_aceitas = {s.upper() for s in situacoes_aceitas}
        self.sessao = sessao or requests.Session()
        self.sessao.headers["User-Agent"] = "robo-conciliacao/1.0"
        self._cache: dict[str, dict] = {}

    def consultar(self, cnpj: str) -> dict:
        """Retorna {'razao_social', 'situacao'}. 404 = negócio; rede/5xx/429 = sistema."""
        if cnpj in self._cache:
            return self._cache[cnpj]
        erros = []
        for modelo in self.provedores:
            url = modelo.format(cnpj=cnpj)
            try:
                r = self.sessao.get(url, timeout=self.timeout)
            except requests.RequestException as e:
                erros.append(f"{url.split('/')[2]}: {e.__class__.__name__}")
                continue
            if r.status_code in (400, 404):
                raise BusinessRuleException("CNPJ não encontrado na Receita Federal")
            if r.status_code != 200:
                erros.append(f"{url.split('/')[2]}: HTTP {r.status_code}")
                continue
            dados = r.json()
            if dados.get("status") == "ERROR":  # formato de erro da ReceitaWS
                raise BusinessRuleException(f"CNPJ rejeitado pela API: {dados.get('message', '')}")
            resultado = {
                "razao_social": dados.get("razao_social") or dados.get("nome") or "",
                "situacao": (dados.get("descricao_situacao_cadastral") or dados.get("situacao") or "").upper(),
            }
            self._cache[cnpj] = resultado
            return resultado
        raise SystemException("APIs de CNPJ indisponíveis: " + " | ".join(erros))

    def validar(self, cnpj: str) -> dict:
        info = self.consultar(cnpj)
        if info["situacao"] not in self.situacoes_aceitas:
            raise BusinessRuleException(
                f"Empresa '{info['razao_social']}' com situação cadastral {info['situacao'] or 'desconhecida'}")
        return info
