'''
Respostas padrão: toda resposta dada a uma pergunta nova (por você ou pelo
agente) é salva e vira o PADRÃO para a mesma pergunta nas próximas vagas.

Você pode alterar ou apagar qualquer uma na tela "Respostas salvas" do painel
(http://127.0.0.1:5000/respostas) ou direto em respostas_salvas.json.
Uma resposta que você editou na tela nunca é sobrescrita pelo agente.

Se o arquivo for alterado com o robô rodando, ele recarrega sozinho.
'''

import json
import os
import threading
import time
from contextlib import contextmanager
from datetime import datetime

from .texto import normalizar

ORIGENS = {"voce": "Você (na hora)", "agente": "Agente Ollama", "tela": "Editada por você",
           "pendente": "Pendente (falta sua resposta)"}


class Memoria:
    def __init__(self, caminho: str):
        self.caminho = caminho
        self._lock = threading.RLock()
        self._mtime = None
        self.itens: dict[str, dict] = {}
        self._carregar()

    @staticmethod
    def chave(label: str) -> str:
        return normalizar(label).strip(" ?:*.")

    # ------------------------------------------------------------ arquivo
    def _carregar(self):
        try:
            with open(self.caminho, "r", encoding="utf-8") as f:
                dados = json.load(f)
            self.itens = dados if isinstance(dados, dict) else {}
            self._mtime = os.path.getmtime(self.caminho)
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            self.itens = {}
            self._mtime = None

    def _recarregar_se_mudou(self):
        try:
            m = os.path.getmtime(self.caminho)
        except OSError:
            return
        if m != self._mtime:
            self._carregar()

    @contextmanager
    def _trava(self):
        '''Trava entre processos (vários robôs em paralelo gravam no mesmo arquivo).'''
        trava = self.caminho + ".lock"
        os.makedirs(os.path.dirname(os.path.abspath(trava)), exist_ok=True)
        fd, inicio = None, time.time()
        while fd is None:
            try:
                fd = os.open(trava, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(trava) > 30:   # trava esquecida por um robô que caiu
                        os.remove(trava)
                        continue
                except OSError:
                    pass
                if time.time() - inicio > 10:
                    break   # segue sem trava em vez de travar o robô
                time.sleep(0.05)
        try:
            with self._lock:
                self._carregar()          # sempre a versão mais nova antes de alterar
                yield
        finally:
            if fd is not None:
                os.close(fd)
                try:
                    os.remove(trava)
                except OSError:
                    pass

    def _gravar(self):
        pasta = os.path.dirname(os.path.abspath(self.caminho))
        os.makedirs(pasta, exist_ok=True)
        tmp = self.caminho + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.itens, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.caminho)
        self._mtime = os.path.getmtime(self.caminho)

    # ------------------------------------------------------------- leitura
    def buscar(self, label: str) -> dict | None:
        with self._lock:
            self._recarregar_se_mudou()
            return self.itens.get(self.chave(label))

    def listar(self) -> list[dict]:
        with self._lock:
            self._recarregar_se_mudou()
            return [dict(v, chave=k) for k, v in
                    sorted(self.itens.items(), key=lambda kv: kv[1].get("atualizado_em", ""), reverse=True)]

    def exemplos(self, limite: int = 30) -> list[dict]:
        '''Últimas respostas, usadas como contexto pelo agente.'''
        return [{"pergunta": i["pergunta"], "resposta": i["resposta"]} for i in self.listar()[:limite]]

    # ------------------------------------------------------------- escrita
    def salvar(self, label: str, resposta: str, tipo_campo: str, opcoes=None, origem: str = "voce",
               revisar: bool = False, motivo: str = "") -> bool:
        '''Salva como padrão. Não sobrescreve uma resposta que você editou na tela (exceto pela própria tela).'''
        with self._trava():
            k = self.chave(label)
            atual = self.itens.get(k)
            if atual and atual.get("origem") == "tela" and origem != "tela":
                return False
            if origem == "pendente" and atual and atual.get("origem") != "pendente":
                return False   # já tem resposta: pendência não apaga
            agora = datetime.now().isoformat(timespec="seconds")
            self.itens[k] = {
                "pergunta": label,
                "resposta": resposta,
                "tipo_campo": tipo_campo,
                "opcoes": list(opcoes or (atual or {}).get("opcoes", [])),
                "origem": origem,
                "criado_em": (atual or {}).get("criado_em", agora),
                "atualizado_em": agora,
                "usos": (atual or {}).get("usos", 0),
                "revisar": bool(revisar),
                "motivo": motivo,
            }
            self._gravar()
            return True

    def registrar_pendente(self, label: str, tipo_campo: str, opcoes=None, motivo: str = "", sugestao: str = ""):
        '''Pergunta que o robô não soube responder sozinho: aparece no topo da tela para você responder.'''
        self.salvar(label, "", tipo_campo, opcoes, "pendente", False,
                    (motivo or "") + (f" | sugestão do agente: {sugestao}" if sugestao else ""))

    def registrar_uso(self, label: str):
        with self._trava():
            item = self.itens.get(self.chave(label))
            if item:
                item["usos"] = item.get("usos", 0) + 1
                item["ultimo_uso"] = datetime.now().isoformat(timespec="seconds")
                self._gravar()

    def editar(self, chave: str, resposta: str) -> dict | None:
        with self._lock:
            self._carregar()
            item = self.itens.get(chave)
            if item is None:
                return None
            self.salvar(item["pergunta"], resposta, item.get("tipo_campo", "texto"), item.get("opcoes"), "tela")
            return self.itens[chave]

    def remover(self, chave: str) -> bool:
        with self._trava():
            if self.itens.pop(chave, None) is None:
                return False
            self._gravar()
            return True
