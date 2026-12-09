'''
Assistente que responde as perguntas das candidaturas.

Ordem para cada pergunta do formulário:
  1. Resposta salva  - você (ou o agente) já respondeu essa pergunta antes? usa a mesma.
  2. Regras          - perguntas comuns no Brasil, respondidas pelo seu perfil.
  3. Agente Ollama   - interpreta perguntas novas, usando só fatos do seu perfil.
  4. Pendente        - se ninguém souber, a pergunta aparece na tela "Respostas salvas".
                       O robô pode esperar alguns segundos pela sua resposta na tela
                       (esperar_resposta_seg) ou seguir em frente e pular essa vaga.

Toda resposta nova vira PADRÃO e pode ser alterada na tela.
'''

import json
import os

from .texto import normalizar
from . import opcoes as op
from . import regras
from .memoria import Memoria
from .agente_ollama import AgenteOllama
from .relatorio import Relatorio
import hashlib
import re
import time

__all__ = ["Assistente", "carregar_perfil", "Relatorio"]

_RUIM = re.compile(r"aqui esta|aqui vai|voce nao mencionou|nao mencionou|como (um )?assistente|perfil do candidato|"
                   r"nao (tenho|ha) informac|nao foi informad|candidato nao|resposta:|como ia|desculpe", re.I)


def _resposta_ruim(texto) -> bool:
    '''Resposta do modelo que fala "sobre" a pergunta em vez de responder.'''
    return bool(_RUIM.search(normalizar(texto or "")))


def carregar_perfil(caminho: str) -> dict:
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            dados = json.load(f)
        return {k: v for k, v in dados.items() if not k.startswith("_")}
    except FileNotFoundError:
        print(f"[assistente] Perfil não encontrado em {caminho}. Copie perfil_br.exemplo.json para perfil_br.json e preencha.")
        return {}


class Assistente:
    def __init__(self, perfil: dict, memoria: Memoria, agente: AgenteOllama | None = None,
                 relatorio: Relatorio | None = None, confianca_minima: float = 0.5,
                 confianca_revisao: float = 0.75, esperar_resposta_seg: float = 0):
        self.perfil = perfil
        self.memoria = memoria
        self.agente = agente
        self.relatorio = relatorio or Relatorio()
        self.confianca_minima = confianca_minima      # abaixo disto, o agente não responde
        self.confianca_revisao = confianca_revisao    # abaixo disto, responde mas marca "revisar"
        self.esperar_resposta_seg = esperar_resposta_seg
        self._sem_resposta: set = set()
        self._agente_lento = False

    @classmethod
    def de_config(cls, cfg: dict, perfil: dict, pastas) -> "Assistente":
        agente = None
        if cfg.get("usar_agente_ollama", True):
            agente = AgenteOllama(cfg.get("ollama_url", "http://localhost:11434"),
                                  cfg.get("ollama_modelo", "qwen2.5:7b"), timeout=cfg.get("ollama_timeout", 120))
        return cls(perfil, Memoria(pastas.respostas), agente, Relatorio(pastas.relatorios),
                   float(cfg.get("confianca_minima", 0.5)), float(cfg.get("confianca_revisao", 0.75)),
                   float(cfg.get("esperar_resposta_seg", 0)))

    # ------------------------------------------------------------------
    def _encaixar(self, valor, tipo, opcoes):
        '''Valor final p/ o campo: com opções, o texto exato de uma; sem opções, o próprio valor.'''
        if valor in (None, ""):
            return None
        if not op.uteis(opcoes):
            return str(valor)
        return op.escolher(valor, opcoes, tipo)

    def _registrar(self, label, resposta, fonte, detalhe=""):
        self.relatorio.pergunta(label, resposta, fonte, detalhe)
        return resposta

    def responder(self, label: str, tipo_campo: str = "texto", opcoes=None,
                  descricao_vaga: str | None = None) -> str | None:
        '''
        tipo_campo: "texto", "textarea", "select" ou "radio".
        Retorna o texto a digitar / a opção a escolher, ou None (deixar sem resposta).
        '''
        label = (label or "").strip()
        if not label or normalizar(label) == "unknown":
            return None
        opcoes = op.uteis(opcoes)

        # 1. Memória
        salvo = self.memoria.buscar(label)
        if salvo:
            v = self._encaixar(salvo["resposta"], "texto", opcoes)
            if v is not None:
                self.memoria.registrar_uso(label)
                return self._registrar(label, v, "memoria", "resposta padrão salva")

        # Já tentou esta pergunta nesta vaga e ninguém soube: não pergunta de novo (rapidez)
        chave_vaga = hashlib.md5(((descricao_vaga or "")[:500] + "|" + normalizar(label)).encode()).hexdigest()
        if chave_vaga in self._sem_resposta:
            return None

        # 2. Regras
        r = regras.aplicar(label, tipo_campo, opcoes, self.perfil)
        sugestao = None
        if r is not None:
            v = self._encaixar(r.valor, r.tipo, opcoes)
            if v is not None:
                return self._registrar(label, v, "regra", r.regra)
            sugestao = r.valor
            if r.sensivel:
                # Dado sensível sem opção correspondente: a IA nunca decide.
                return self._pedir(label, tipo_campo, opcoes, sugestao,
                                   r.nota or "Pergunta sobre dado pessoal sensível. Você decide se e como responder.")

        # 3. Agente Ollama
        explicacao = r.nota if r else ""
        if self.agente is not None and not self._agente_lento:
            a = self.agente.interpretar(label, tipo_campo, opcoes, self.perfil, self.memoria.exemplos(),
                                        descricao_vaga, sugestao)
            if a:
                if a["acao"] == "responder" and _resposta_ruim(a["resposta"]):
                    a["acao"] = "perguntar_usuario"
                if a["acao"] == "responder" and a["confianca"] >= self.confianca_minima:
                    v = self._encaixar(a["resposta"], "texto", opcoes) if opcoes else a["resposta"]
                    if v is not None:
                        # Vira resposta padrão (você revisa/altera na tela "Respostas salvas").
                        revisar = a["confianca"] < self.confianca_revisao
                        if tipo_campo != "textarea":
                            self.memoria.salvar(label, v, tipo_campo, opcoes, "agente", revisar, a["motivo"])
                        return self._registrar(label, v, "agente",
                                               f'confiança {a["confianca"]:.0%}{" (revisar)" if revisar else ""}: {a["motivo"]}')
                sugestao = a["resposta"] or sugestao
                explicacao = a["pergunta_para_usuario"] or a["motivo"] or explicacao

            elif self.agente.falhas_seguidas >= 2:
                # Ollama lento/travado: desliga nesta rodada para não perder 1 minuto por pergunta
                self._agente_lento = True

        # 4. Texto longo sem resposta: usa a sua apresentação do perfil
        if tipo_campo == "textarea" and self.perfil.get("apresentacao"):
            return self._registrar(label, self.perfil["apresentacao"], "regra", "apresentação do perfil")

        # 5. Você
        r_final = self._pedir(label, tipo_campo, opcoes, sugestao, explicacao)
        if r_final is None:
            self._sem_resposta.add(chave_vaga)
        return r_final

    def _pedir(self, label, tipo_campo, opcoes, sugestao, explicacao):
        '''Ninguém soube: vira pendente na tela. Opcionalmente espera você responder lá.'''
        if tipo_campo == "textarea":
            return self._registrar(label, None, "pendente", explicacao)
        self.memoria.registrar_pendente(label, tipo_campo, opcoes, explicacao, sugestao or "")
        limite = time.time() + self.esperar_resposta_seg
        while time.time() < limite:
            time.sleep(2)
            item = self.memoria.buscar(label)
            if item and item.get("resposta"):
                v = self._encaixar(item["resposta"], "texto", opcoes)
                if v is not None:
                    return self._registrar(label, v, "voce", "respondida na tela durante a candidatura")
        return self._registrar(label, None, "pendente", explicacao)
