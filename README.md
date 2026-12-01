# Robô de Conciliação e Faturamento (RPA em Python)

Robô de back-office financeiro que lê faturas de fornecedores em PDF, valida os dados, confere o CNPJ na Receita Federal e lança cada fatura no módulo **Contas a Pagar** do [erp-fullstack](https://github.com/DeividiLuccasdev/erp-fullstack), com relatório Excel e resumo por e-mail ou Slack/Teams no final.

```
E-mail (IMAP) ou pasta ──► PDF ──► Regex ──► BrasilAPI / ReceitaWS ──► ERP (Playwright) ──► Excel + notificação
```

## Demonstração

[![Robô lançando faturas no Contas a Pagar do erp-fullstack](docs/demo-capa.jpg)](docs/demo-robo-rpa.mp4)

▶️ [Assista ao vídeo (14 s)](docs/demo-robo-rpa.mp4): o robô faz login, abre *Contas a Pagar*, lança as faturas válidas e recebe os protocolos; no fim, o próprio ERP recusa a nota duplicada. O vídeo foi gravado pelo robô com a opção `erp.gravar_video`.

## O fluxo

| # | Etapa | O que faz |
| --- | --- | --- |
| 1 | **Gatilho e leitura** | Busca no Gmail/Outlook (IMAP) os e-mails com o assunto configurado (ex.: "Fatura Fornecedor") e baixa os PDFs anexos. Também funciona só com uma pasta de entrada. |
| 2 | **Extração** | Lê o texto do PDF e extrai, com Regex tolerante a variações de layout, **CNPJ, valor total, vencimento e número da nota**. |
| 3 | **Validação e enriquecimento** | Confere os dígitos verificadores do CNPJ, consulta a **BrasilAPI** (com **ReceitaWS** de reserva), recusa empresas que não estejam `ATIVA` e busca a razão social oficial. |
| 4 | **Input no sistema** | Abre o erp-fullstack no navegador (Playwright), faz login, entra em *Contas a Pagar*, preenche o formulário e guarda o **protocolo** gerado (`CP-000001`). |
| 5 | **Relatório e notificação** | Gera um Excel com o status de cada fatura e uma aba de resumo, e envia o resumo por e-mail (SMTP, com a planilha anexa) e/ou webhook do Slack/Teams. |

## O que vai além do caminho feliz

**Arquitetura modular no estilo REFramework.** `main.py` é só a máquina de estados; cada estado é um módulo:

```
Inicialização ──► Obter Dados ──► Processar Transação (1 por PDF) ──► Encerramento
```

**Configuração externa.** URLs, pastas, número de tentativas, filtros de e-mail e destinatários ficam em [`config/config.json`](config/config.json). Credenciais ficam no `.env` (fora do Git), nunca no código.

**Exceção de negócio vs. exceção de sistema.**

| Tipo | Exemplos | O que o robô faz |
| --- | --- | --- |
| `BusinessRuleException` | PDF sem valor, CNPJ com dígito errado, empresa INAPTA/BAIXADA, nota já lançada no ERP | Não repete. Registra o motivo, move o PDF para `dados/erros` e segue para o próximo. |
| `SystemException` | ERP lento ou fora do ar, API de CNPJ com erro 5xx/429, falha de rede | **Retry** com espera progressiva (padrão: 3 tentativas). No ERP, reinicia o navegador e faz login de novo antes de cada nova tentativa. Se esgotar, registra e segue. |

Um erro numa fatura nunca derruba a fila. Só uma falha na inicialização (ex.: ERP inacessível) interrompe a execução, e mesmo assim o relatório e o resumo são gerados.

**Logs estruturados.** Cada execução grava `logs/execucao_AAAAMMDD_HHMMSS.txt` (legível) e `.csv` (para filtrar no Excel), com data/hora, nível (`INFO`, `WARNING`, `ERROR`, `CRITICAL`), etapa, arquivo e mensagem.

**Sem reprocessamento.** Cada PDF sai da entrada ao terminar (`processados/` ou `erros/`). E o ERP recusa a mesma nota do mesmo fornecedor (índice único no banco), então nem duas execuções simultâneas duplicam um lançamento.

## Exemplo de execução

Com as 7 faturas de teste (`ferramentas/gerar_faturas_teste.py`):

```
INFO    | Processamento | fatura_001_petrobras.pdf        | Extraído: nota 1001, CNPJ 33.000.167/0001-01, R$ 15430.90, vencimento 16/12/2026.
INFO    | Processamento | fatura_001_petrobras.pdf        | CNPJ válido: PETROLEO BRASILEIRO S A PETROBRAS (ATIVA).
WARNING | Processamento | fatura_004_sem_valor.pdf        | Erro de negócio: Valor total não encontrado
WARNING | Processamento | fatura_005_cnpj_invalido.pdf    | Erro de negócio: CNPJ 12.345.678/0001-00 com dígito verificador inválido
WARNING | Processamento | fatura_006_cnpj_inapto.pdf      | Erro de negócio: Empresa 'Z R DE BRITO EMPREITEIRA' com situação cadastral INAPTA
INFO    | Encerramento  | -                               | Resumo: Total de faturas=7, Sucesso=4, Erro de Negócio=3, Erro de Sistema=0
```

Com o ERP ligado, a `fatura_007_duplicada.pdf` (mesma nota da 001) também vira erro de negócio, porque o ERP responde "Nota duplicada".

## Como rodar

Pré-requisitos: Python 3.11+ e, para lançar no ERP, o [erp-fullstack](https://github.com/DeividiLuccasdev/erp-fullstack) rodando, com o módulo Contas a Pagar (branch [`feat/contas-a-pagar`](https://github.com/DeividiLuccasdev/erp-fullstack/tree/feat/contas-a-pagar)).

```bash
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
copy .env.example .env            # e preencha ERP_USUARIO / ERP_SENHA
```

```bash
python ferramentas/gerar_faturas_teste.py   # cria 7 PDFs em dados/entrada
python main.py                              # execução completa (precisa do ERP)
python main.py --sem-erp                    # simulação: extrai e valida, sem lançar no ERP
```

Para ler do e-mail, mude `entrada.origem` para `"imap"` no `config.json` e preencha `IMAP_USUARIO`/`IMAP_SENHA` (no Gmail, use uma **senha de app**). Para ver o navegador trabalhando, mude `erp.headless` para `false`. Para guardar um **vídeo da execução** como evidência, ligue `erp.gravar_video` (o `.webm` vai para `dados/saida/videos`); `erp.lentidao_ms` deixa as ações mais lentas para quem for assistir. Se o vídeo sair em branco (acontece com o Chromium sem janela do Playwright em algumas máquinas Windows), use `erp.canal: "chrome"` para gravar com o Chrome instalado.

## Testes

```bash
pytest
```

18 testes cobrem a extração com layouts diferentes, os dígitos verificadores, PDFs corrompidos, o fallback entre as APIs, a separação negócio/sistema, o retry (repete erro de sistema, nunca repete erro de negócio) e o relatório. As APIs são simuladas, então os testes rodam offline.

## Estrutura

```
main.py                     # máquina de estados (REFramework)
config/config.json          # configuração externa
robo/
├── framework/              # config, logger, exceções, retry
├── etapas/                 # inicializacao, obter_transacoes, processar_transacao, encerramento
├── servicos/               # email_entrada, extrator_pdf, cnpj_api, erp_web, relatorio_excel, notificacao
└── modelos.py              # Fatura e Transacao
ferramentas/                # gerador de faturas de teste
tests/
```

## Stack

Python · pypdf · Regex · requests · Playwright · openpyxl · imaplib/smtplib · pytest
