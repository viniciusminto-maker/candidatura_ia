'''
Liga, acompanha e para os robôs. Usado pelo painel.

- Divide as buscas (cargo × cidade/remoto) entre os robôs.
- Cada robô é um processo com o próprio Chrome e o próprio log.
- "Parar" cria o arquivo dados/PARAR: cada robô termina a vaga atual e sai.
- No fim, junta os relatórios dos robôs num relatório geral.
'''

import glob
import json
import os
import subprocess
import sys
import threading
import time
from dataclasses import asdict

from ..assistente.relatorio import Relatorio
from ..config import Pastas, ler_config
from .historico import Historico
from .linkedin import montar_buscas


def dividir(itens: list, n: int) -> list[list]:
    partes = [[] for _ in range(max(1, n))]
    for i, item in enumerate(itens):
        partes[i % len(partes)].append(item)
    return [p for p in partes if p]


class Orquestrador:
    def __init__(self, pastas: Pastas | None = None, comando=None):
        self.pastas = pastas or Pastas()
        self.processos: list[tuple[str, subprocess.Popen]] = []
        self.inicio = 0.0
        self.teste = False
        self.relatorio_geral = ""
        self._lock = threading.Lock()
        # comando(robo, arquivo_buscas, teste) -> lista de argumentos (troca nos testes)
        self.comando = comando or (lambda robo, arq, teste: [sys.executable, "-m", "candidatura.robo.executor",
                                                             "--robo", robo, "--buscas", arq] + (["--teste"] if teste else []))

    @property
    def rodando(self) -> bool:
        return any(p.poll() is None for _, p in self.processos)

    def iniciar(self, robos: int | None = None, teste: bool = False) -> dict:
        with self._lock:
            if self.rodando:
                return {"ok": False, "erro": "Já está rodando."}
            cfg = ler_config(self.pastas)
            buscas = montar_buscas(cfg)
            if not buscas:
                return {"ok": False, "erro": "Escolha os cargos e a cidade (ou Remoto) em Meu perfil."}
            n = max(1, min(5, int(robos or cfg.get("robos_em_paralelo") or 1)))
            grupos = dividir(buscas, n)
            self.pastas.criar()
            try:
                os.remove(self.pastas.parar)
            except FileNotFoundError:
                pass
            Historico(self.pastas.historico, self.pastas.reservas).limpar_reservas()
            self.processos, self.inicio, self.teste, self.relatorio_geral = [], time.time(), teste, ""
            threading.Thread(target=self._lancar, args=(grupos, cfg), daemon=True).start()
            return {"ok": True, "robos": len(grupos), "buscas": [b.descricao for b in buscas]}

    def _lancar(self, grupos, cfg):
        raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        for i, grupo in enumerate(grupos, start=1):
            if os.path.exists(self.pastas.parar):
                break
            arq = os.path.join(self.pastas.raiz, f".buscas_robo{i}.json")
            with open(arq, "w", encoding="utf-8") as f:
                json.dump([asdict(b) for b in grupo], f, ensure_ascii=False)
            log = open(os.path.join(self.pastas.logs, f"robo{i}.log"), "w", encoding="utf-8")
            env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", CANDIDATURA_DADOS=self.pastas.raiz)
            kw = {"cwd": raiz, "stdout": log, "stderr": subprocess.STDOUT, "env": env}
            if os.name == "nt":
                kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
            p = subprocess.Popen(self.comando(str(i), arq, self.teste), **kw)
            with self._lock:
                self.processos.append((f"robo{i}", p))
            if i < len(grupos):
                espera = float(cfg.get("intervalo_entre_robos_seg", 45) or 0)
                fim = time.time() + espera
                while time.time() < fim and not os.path.exists(self.pastas.parar):
                    time.sleep(0.5)
        while self.rodando:
            time.sleep(2)
        self._juntar_relatorios()

    def _juntar_relatorios(self):
        jsons = [a for a in glob.glob(os.path.join(self.pastas.relatorios, "relatorio_*_robo*.json"))
                 if os.path.getmtime(a) >= self.inicio - 5]
        if jsons:
            geral = Relatorio.mesclar(sorted(jsons), self.pastas.relatorios)
            caminho = geral.salvar("geral")
            self.relatorio_geral = os.path.basename(caminho) if caminho else ""

    def parar(self, forcar_apos: float = 90) -> dict:
        '''Pede para os robôs pararem após a vaga atual; força depois de `forcar_apos` segundos.'''
        self.pastas.criar()
        open(self.pastas.parar, "w").close()

        def forcar():
            fim = time.time() + forcar_apos
            while time.time() < fim and self.rodando:
                time.sleep(1)
            for _, p in self.processos:
                if p.poll() is None:
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    else:
                        p.terminate()
        threading.Thread(target=forcar, daemon=True).start()
        return {"ok": True}

    def status(self) -> dict:
        return {"rodando": self.rodando, "parando": os.path.exists(self.pastas.parar) and self.rodando,
                "teste": self.teste,
                "robos": [{"nome": n, "rodando": p.poll() is None, "codigo": p.poll()} for n, p in self.processos],
                "relatorio_geral": self.relatorio_geral}

    def log(self, linhas: int = 200) -> str:
        '''Últimas linhas de todos os robôs, em ordem de horário.'''
        todas = []
        for arq in sorted(glob.glob(os.path.join(self.pastas.logs, "robo*.log"))):
            if os.path.getmtime(arq) < self.inicio - 5:
                continue
            try:
                with open(arq, encoding="utf-8", errors="replace") as f:
                    todas += [l.rstrip("\n") for l in f.readlines()[-linhas:]]
            except OSError:
                continue
        todas.sort(key=lambda l: l[:10] if l.startswith("[") else "")
        return "\n".join(todas[-linhas:])
