'''
Histórico de candidaturas (dados/historico.csv) e reserva de vagas entre robôs.
'''

import csv
import os
import threading
from datetime import datetime

COLUNAS = ["data", "status", "titulo", "empresa", "local", "link", "id", "robo", "curriculo", "detalhe"]
_trava = threading.Lock()


class Historico:
    def __init__(self, caminho: str, pasta_reservas: str):
        self.caminho = caminho
        self.reservas = pasta_reservas
        os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
        os.makedirs(pasta_reservas, exist_ok=True)

    def ids_feitos(self) -> set[str]:
        '''Vagas já enviadas (ou já candidatadas antes) — nunca tenta de novo.'''
        feitos = set()
        try:
            with open(self.caminho, encoding="utf-8", newline="") as f:
                for linha in csv.DictReader(f):
                    if linha.get("status") in ("enviada", "já candidatado"):
                        feitos.add(linha.get("id", ""))
        except FileNotFoundError:
            pass
        return feitos

    def registrar(self, **dados):
        dados.setdefault("data", datetime.now().strftime("%Y-%m-%d %H:%M"))
        linha = {c: str(dados.get(c, "") or "").replace("\n", " ")[:500] for c in COLUNAS}
        with _trava:
            novo = not os.path.exists(self.caminho)
            with open(self.caminho, "a", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=COLUNAS)
                if novo:
                    w.writeheader()
                w.writerow(linha)

    def reservar(self, job_id: str, robo: str) -> bool:
        '''Só um robô pega cada vaga.'''
        try:
            fd = os.open(os.path.join(self.reservas, f"{job_id}.lock"), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, robo.encode())
            os.close(fd)
            return True
        except FileExistsError:
            return False

    def limpar_reservas(self):
        for nome in os.listdir(self.reservas):
            if nome.endswith(".lock"):
                try:
                    os.remove(os.path.join(self.reservas, nome))
                except OSError:
                    pass

    def ler(self, limite: int = 200) -> list[dict]:
        try:
            with open(self.caminho, encoding="utf-8", newline="") as f:
                linhas = list(csv.DictReader(f))
        except FileNotFoundError:
            return []
        return linhas[-limite:][::-1]
