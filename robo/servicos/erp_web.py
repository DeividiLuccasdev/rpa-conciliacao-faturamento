"""Input em sistema web: lança a fatura no módulo Contas a Pagar do erp-fullstack via navegador (Playwright).

O ERP é uma SPA em React (sem rotas por URL): o robô faz login, clica no menu
"Contas a Pagar", abre "+ Nova Conta", preenche o formulário e lê o protocolo.
"""
from pathlib import Path

from playwright.sync_api import Browser, Page, Playwright, sync_playwright
from playwright.sync_api import TimeoutError as PwTimeout

from robo.framework.excecoes import BusinessRuleException, SystemException
from robo.modelos import Fatura

# Mensagens do ERP que indicam problema no DADO (não adianta repetir)
_ERROS_NEGOCIO = ("duplicada", "dados inválidos", "inválido")
# Conflito de concorrência (409 "Conflito com outra operação simultânea"), banco ocupado
# (503) e chave de idempotência ainda em uso: transitórios, então vale o retry
_ERROS_TRANSITORIOS = ("conflito", "simultânea", "tente novamente", "ocupado")
_MENU = "nav button:has-text('Contas a Pagar')"


class ERPWeb:
    def __init__(self, url_base: str, usuario: str, senha: str, headless: bool = True,
                 timeout_ms: int = 8000, navegador: str = "chromium",
                 pasta_video: Path | None = None, lentidao_ms: int = 0, canal: str = ""):
        self.url_base = url_base.rstrip("/")
        self.usuario, self.senha = usuario, senha
        self.headless, self.timeout_ms, self.navegador = headless, timeout_ms, navegador
        self.pasta_video, self.lentidao_ms = pasta_video, lentidao_ms
        self.canal = canal  # "chrome"/"msedge" usa o navegador instalado em vez do Chromium do Playwright
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self.page: Page | None = None

    # ---------- ciclo de vida ----------
    def abrir(self) -> None:
        self._pw = sync_playwright().start()
        opcoes_launch = {"headless": self.headless, "slow_mo": self.lentidao_ms}
        if self.canal:
            opcoes_launch["channel"] = self.canal
        self._browser = getattr(self._pw, self.navegador).launch(**opcoes_launch)
        opcoes = {"viewport": {"width": 1280, "height": 720}}
        if self.pasta_video:  # evidência da execução: um .webm por sessão do navegador
            opcoes |= {"record_video_dir": str(self.pasta_video), "record_video_size": {"width": 1280, "height": 720}}
        self.page = self._browser.new_context(**opcoes).new_page()
        self.page.set_default_timeout(self.timeout_ms)
        self.login()

    def fechar(self) -> None:
        # fechar o contexto antes do navegador é o que finaliza o arquivo de vídeo
        for acao in (lambda: self.page and self.page.context.close(),
                     lambda: self._browser and self._browser.close(), lambda: self._pw and self._pw.stop()):
            try:
                acao()
            except Exception:
                pass
        self._browser = self._pw = self.page = None

    def reiniciar(self) -> None:
        """Usado após erro de sistema: começa do zero, com sessão nova."""
        self.fechar()
        self.abrir()

    # ---------- ações ----------
    def login(self) -> None:
        p = self.page
        try:
            p.goto(self.url_base)
            if p.locator("#email").count():
                p.fill("#email", self.usuario)
                p.fill("#senha", self.senha)
                p.click("#entrar")
                p.wait_for_selector(f"{_MENU}, .erro-login")
                if p.locator(".erro-login").count():
                    raise SystemException(
                        f"Login no ERP recusado ({p.inner_text('.erro-login').strip()}): "
                        "confira ERP_USUARIO/ERP_SENHA no .env")
        except PwTimeout as e:
            raise SystemException(f"ERP não respondeu no login: {e.message.splitlines()[0]}") from e

    def _abrir_formulario(self) -> None:
        p = self.page
        if p.locator("#email").count():  # sessão expirou (token de 8h)
            self.login()
        p.click(_MENU)
        p.click("#nova-conta")
        p.wait_for_selector("#numero_nota")

    def buscar_protocolo(self, f: Fatura) -> str | None:
        """Procura na lista do ERP a conta desta nota/CNPJ e devolve o protocolo, se existir."""
        p = self.page
        p.click(_MENU)
        p.wait_for_selector("table tbody tr")
        cnpj = "".join(ch for ch in f.cnpj if ch.isdigit())
        for linha in p.locator("table tbody tr").all():
            celulas = [c.strip() for c in linha.locator("td").all_inner_texts()]
            if len(celulas) >= 4 and celulas[1] == f.numero_nota and \
                    "".join(ch for ch in celulas[3] if ch.isdigit()) == cnpj:
                return celulas[0]
        return None

    def lancar_fatura(self, f: Fatura, reenvio: bool = False) -> str:
        """Preenche e envia o formulário. Retorna o protocolo gerado pelo ERP (ex.: CP-000012).

        `reenvio=True` quando é um retry: se o ERP disser "duplicada", a tentativa anterior
        provavelmente gravou e só a resposta se perdeu (timeout). Aí recupera o protocolo
        da lista em vez de acusar erro de negócio."""
        p = self.page
        try:
            self._abrir_formulario()
            p.fill("#numero_nota", f.numero_nota)
            p.fill("#cnpj", f.cnpj)
            p.fill("#razao_social", f.razao_social or "")
            p.fill("#valor", f"{f.valor_total:.2f}".replace(".", ","))
            p.fill("#vencimento", f.data_vencimento.isoformat())
            p.click("#salvar")
            p.wait_for_selector("#protocolo, .alerta-erro")
        except PwTimeout as e:
            raise SystemException(f"ERP lento ou fora do ar: {e.message.splitlines()[0]}") from e

        if p.locator(".alerta-erro").count():
            msg = p.inner_text(".alerta-erro").strip()
            if any(t in msg.lower() for t in _ERROS_TRANSITORIOS):
                raise SystemException(f"Conflito/indisponibilidade temporária no ERP: {msg}")
            if reenvio and "duplicada" in msg.lower():
                protocolo = self.buscar_protocolo(f)
                if protocolo:
                    return protocolo
            if any(t in msg.lower() for t in _ERROS_NEGOCIO):
                raise BusinessRuleException(f"ERP recusou: {msg}")
            raise SystemException(f"ERP retornou erro: {msg}")
        return p.inner_text("#protocolo").strip()
