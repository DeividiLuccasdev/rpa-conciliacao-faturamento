import json
import logging
import multiprocessing as mp
import threading
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from robo.etapas import obter_transacoes
from robo.etapas.contexto import Contexto
from robo.etapas.processar_transacao import _conferir_diario
from robo.framework.config import Config
from robo.framework.excecoes import BusinessRuleException
from robo.framework.trava import RoboJaEmExecucao, TravaInstancia
from robo.modelos import Fatura, Transacao
from robo.servicos.diario import DiarioLancamentos

log = logging.getLogger("robo-teste")
log.addHandler(logging.NullHandler())


# ---------------- trava de instância ----------------

def test_segunda_instancia_e_recusada(tmp_path):
    arq = tmp_path / "robo.lock"
    with TravaInstancia(arq):
        with pytest.raises(RoboJaEmExecucao):
            TravaInstancia(arq).adquirir()
    assert not arq.exists()  # liberada ao sair


def test_trava_orfa_de_processo_morto_e_assumida(tmp_path):
    arq = tmp_path / "robo.lock"
    arq.write_text(json.dumps({"pid": 999_999_9, "inicio": "2026-01-01T00:00:00"}))
    t = TravaInstancia(arq)
    t.adquirir()
    assert t.assumiu_orfa["pid"] == 999_999_9
    t.liberar()


def _tentar_travar(arq: str, fila):
    try:
        with TravaInstancia(Path(arq)):
            fila.put("ok")
            time.sleep(1.5)
    except RoboJaEmExecucao:
        fila.put("recusada")


def test_cinco_execucoes_simultaneas_so_uma_roda(tmp_path):
    fila = mp.Queue()
    procs = [mp.Process(target=_tentar_travar, args=(str(tmp_path / "robo.lock"), fila)) for _ in range(5)]
    for p in procs:
        p.start()
    for p in procs:
        p.join(30)
    resultados = sorted(fila.get() for _ in procs)
    assert resultados == ["ok", "recusada", "recusada", "recusada", "recusada"]


# ---------------- reserva atômica dos PDFs ----------------

def _contexto(tmp_path) -> Contexto:
    cfg = Config({
        "geral": {"pasta_entrada": str(tmp_path / "entrada"), "pasta_em_processamento": str(tmp_path / "proc"),
                  "max_tentativas_sistema": 1, "espera_entre_tentativas_seg": 0},
        "entrada": {"origem": "pasta"},
    })
    return Contexto(config=cfg, log=log)


def test_quatro_disputando_os_mesmos_pdfs_cada_um_vai_para_um_so(tmp_path):
    entrada, reservados = tmp_path / "entrada", tmp_path / "proc"
    entrada.mkdir()
    reservados.mkdir()
    arquivos = [entrada / f"f{i:03}.pdf" for i in range(300)]
    for a in arquivos:
        a.write_bytes(b"%PDF")

    ganhos: list[list[str]] = [[] for _ in range(4)]
    erros: list[BaseException] = []
    barreira = threading.Barrier(4)

    def disputar(i):
        barreira.wait()
        try:
            for pdf in arquivos:  # todos tentam todos, na mesma ordem: disputa máxima
                if obter_transacoes.reservar(pdf, reservados):
                    ganhos[i].append(pdf.name)
        except BaseException as e:  # noqa: BLE001
            erros.append(e)

    threads = [threading.Thread(target=disputar, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not erros, erros
    todos = [n for g in ganhos for n in g]
    assert len(todos) == 300 and len(set(todos)) == 300  # nenhum perdido, nenhum repetido
    assert not list(reservados.glob(".*.reserva"))  # nenhum marcador esquecido


def test_sobras_de_execucao_interrompida_sao_retomadas(tmp_path):
    (tmp_path / "proc").mkdir()
    (tmp_path / "proc" / "interrompida.pdf").write_bytes(b"%PDF")
    c = _contexto(tmp_path)
    obter_transacoes.executar(c)
    assert [(t.arquivo.name, t.origem) for t in c.fila] == [("interrompida.pdf", "retomado")]


# ---------------- diário de lançamentos ----------------

def _transacao(nota="1001"):
    return Transacao(Path("x.pdf"), fatura=Fatura(nota, "33000167000101", Decimal("10"), date(2027, 1, 1)))


def test_mesmo_arquivo_ja_lancado_nao_e_relancado(tmp_path):
    c = _contexto(tmp_path)
    c.diario = DiarioLancamentos(tmp_path / "diario.jsonl")
    c.diario.registrar("33000167000101", "1001", "CP-000007", Path("a.pdf"), "hash-a")

    t = _transacao()
    msg = _conferir_diario(c, t, "hash-a")
    assert "não relançada" in msg and t.protocolo_erp == "CP-000007"


def test_outro_arquivo_com_a_mesma_nota_e_erro_de_negocio(tmp_path):
    c = _contexto(tmp_path)
    c.diario = DiarioLancamentos(tmp_path / "diario.jsonl")
    c.diario.registrar("33000167000101", "1001", "CP-000007", Path("a.pdf"), "hash-a")

    with pytest.raises(BusinessRuleException, match="outro arquivo"):
        _conferir_diario(c, _transacao(), "hash-b")


def test_nota_nova_segue_o_fluxo(tmp_path):
    c = _contexto(tmp_path)
    c.diario = DiarioLancamentos(tmp_path / "diario.jsonl")
    assert _conferir_diario(c, _transacao("555"), "hash") is None


def test_diario_sobrevive_entre_execucoes_e_ignora_linha_truncada(tmp_path):
    arq = tmp_path / "diario.jsonl"
    DiarioLancamentos(arq).registrar("33000167000101", "1001", "CP-000001", Path("a.pdf"), "h")
    with open(arq, "a", encoding="utf-8") as f:
        f.write('{"chave": "333:9", "protocolo": "CP-0')  # queda no meio da escrita

    novo = DiarioLancamentos(arq)  # "próxima execução"
    assert novo.buscar("33000167000101", "1001")["protocolo"] == "CP-000001"
    assert novo.buscar("333", "9") is None
