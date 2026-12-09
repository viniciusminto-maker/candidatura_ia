'''
Um robô: abre o Chrome, entra no LinkedIn e se candidata às vagas das buscas dele.

    python -m candidatura.robo.executor --robo 1 --buscas dados/.buscas_robo1.json [--teste]

Normalmente é iniciado pelo painel (botão Iniciar), não à mão.
'''

import argparse
import json
import os
import random
import sys
import time
import traceback
from datetime import datetime

from ..assistente import Assistente
from ..assistente.texto import tem
from ..config import Pastas, ler_config, ler_perfil
from . import linkedin as li
from .formulario import Formulario, descartar
from .historico import Historico
from .navegador import abrir_chrome, pausa


def _cita_local(t: str) -> bool:
    '''O cartão da busca mostra uma cidade/UF? (só então dá para pular sem abrir a vaga)'''
    import re
    return bool(re.search(r",\s*[A-Z]{2}\b|Brasil|Brazil|Regi[aã]o|\((Presencial|H[ií]brido|Remoto)\)", t or ""))


_GENERICAS = {"analista", "assistente", "auxiliar", "especialista", "tecnico", "coordenador", "gerente", "consultor",
              "desenvolvedor", "pleno", "senior", "junior", "jr", "pl", "sr", "de", "da", "do", "em", "e", "of", "and",
              "the", "para", "com", "ii", "iii", "i"}


def palavras_chave(cargo: str) -> list[str]:
    '''"Analista de Sistemas" -> ["sistema"]; "Desenvolvedor Python" -> ["python"].'''
    ps = [w.rstrip("s") if len(w) > 4 else w for w in li.normalizar(cargo).replace("/", " ").split()]
    chave = [w for w in ps if w not in _GENERICAS and len(w) > 1]
    return chave or ps


_EN = {"sistema": "system", "dado": "data", "suporte": "support", "processo": "process", "negocio": "business",
       "infraestrutura": "infrastructure", "rede": "network", "seguranca": "security", "projeto": "project",
       "qualidade": "quality", "teste": "test", "produto": "product"}


def titulo_combina(titulo: str, cargo: str) -> bool:
    t = li.normalizar(titulo)
    chaves = palavras_chave(cargo)
    return any(k in t or (_EN.get(k) and _EN[k] in t) for k in chaves)


def log_para(robo: str):
    def log(msg: str):
        print(f"[{datetime.now():%H:%M:%S}] [{robo}] {msg}", flush=True)
    return log


class Robo:
    def __init__(self, nome: str, buscas: list[li.Busca], cfg: dict, pastas: Pastas, teste: bool = False):
        self.nome = nome
        self.buscas = buscas
        self.cfg = cfg
        self.pastas = pastas
        self.teste = teste or bool(cfg.get("modo_teste"))
        self.log = log_para(nome)
        self.hist = Historico(pastas.historico, pastas.reservas)
        self.assistente = Assistente.de_config(cfg, ler_perfil(pastas), pastas)
        self.enviadas = 0
        self.drv = None

    # --------------------------------------------------------------- controle
    def deve_parar(self) -> bool:
        return os.path.exists(self.pastas.parar)

    def limite_atingido(self) -> bool:
        return self.enviadas >= int(self.cfg.get("max_candidaturas_por_execucao") or 50)

    def evitar(self, v: li.Vaga) -> str:
        if self.cfg.get("evitar_empresas") and tem(v.empresa, *self.cfg["evitar_empresas"]):
            return "empresa na lista de evitar"
        palavras = self.cfg.get("evitar_palavras") or []
        if palavras and tem(v.titulo + " " + v.descricao, *palavras):
            return "palavra na lista de evitar"
        return ""

    def _reabrir_se_caiu(self, erro) -> bool:
        '''O Chrome fechou/travou: abre de novo e continua de onde parou.'''
        msg = str(erro).lower()
        if not any(x in msg for x in ("invalid session", "disconnected", "no such window", "chrome not reachable",
                                       "target window already closed", "session deleted")):
            return False
        # Só a aba fechou: usa outra aba aberta, se houver
        try:
            abas = self.drv.window_handles
            if abas:
                self.drv.switch_to.window(abas[0])
                self.drv.get("https://www.linkedin.com/jobs/")
                return True
        except Exception:
            pass
        self.log("O Chrome deste robô fechou. Abrindo de novo e continuando...")
        try:
            self.drv.quit()
        except Exception:
            pass
        self.drv = abrir_chrome(os.path.join(self.pastas.perfis_chrome, self.nome), bool(self.cfg.get("chrome_invisivel")))
        return li.entrar(self.drv, self.cfg.get("linkedin_email", ""), self.cfg.get("linkedin_senha", ""), self.log,
                         self.deve_parar)

    # ------------------------------------------------------------------ fluxo
    def rodar(self) -> int:
        self.log(f"Começando. {len(self.buscas)} busca(s). " + ("MODO TESTE: não envia nada." if self.teste else ""))
        if self.assistente.agente and not self.assistente.agente.disponivel():
            self.log("Agente Ollama indisponível: perguntas novas vão para a tela como pendentes.")
        try:
            self.drv = abrir_chrome(os.path.join(self.pastas.perfis_chrome, self.nome), bool(self.cfg.get("chrome_invisivel")))
        except Exception as e:
            self.log(f"Não consegui abrir o Chrome: {e}")
            return 2
        try:
            try:
                logado = li.entrar(self.drv, self.cfg.get("linkedin_email", ""), self.cfg.get("linkedin_senha", ""),
                                   self.log, self.deve_parar)
            except Exception as e:
                logado = self._reabrir_se_caiu(e)
                if logado is False and not any(x in str(e).lower() for x in ("window", "session", "disconnected")):
                    raise
            if not logado:
                return 3
            feitos = self.hist.ids_feitos()
            for busca in self.buscas:
                if self.deve_parar() or self.limite_atingido():
                    break
                self.processar_busca(busca, feitos)
        except KeyboardInterrupt:
            self.log("Interrompido.")
        except Exception as e:
            self.log(f"Erro inesperado: {e}")
            traceback.print_exc()
        finally:
            caminho = self.assistente.relatorio.salvar(self.nome)
            if caminho:
                self.log(f"Relatório: {caminho}")
            try:
                self.drv.quit()
            except Exception:
                pass
        self.log(f"Fim. Candidaturas {'testadas' if self.teste else 'enviadas'}: {self.enviadas}.")
        return 0

    def processar_busca(self, b: li.Busca, feitos: set):
        self.log(f"Buscando {b.descricao}")
        for pagina in range(int(self.cfg.get("paginas_por_busca") or 10)):
            if self.deve_parar() or self.limite_atingido():
                return
            ids = li.listar_vagas(self.drv, li.url_busca(b, self.cfg.get("publicadas_em", "semana"), pagina))
            if not ids and pagina == 0:
                li.salvar_pagina(self.drv, self.pastas.logs, f"busca_vazia_{self.nome}")
            novos = [i for i in ids if i not in feitos]
            if b.so_a_cidade:
                # Pula pelo cartão da busca, sem abrir a vaga (bem mais rápido)
                fora = [i for i in novos if _cita_local(li.CARTOES.get(i, "")) and not li.tem(li.CARTOES[i], b.so_a_cidade)]
                if fora:
                    self.log(f"  {len(fora)} vaga(s) de outras cidades ignoradas")
                novos = [i for i in novos if i not in fora]
            if b.modelos == ["Remoto"]:
                # A busca nova às vezes mistura vagas presenciais: no remoto, só fica o que é remoto
                fora = [i for i in novos if li.tem(li.CARTOES.get(i, ""), "(presencial)", "(hibrido)", "(on-site)", "(hybrid)")]
                if fora:
                    self.log(f"  {len(fora)} vaga(s) presenciais/híbridas fora da cidade ignoradas")
                novos = [i for i in novos if i not in fora]
            if self.cfg.get("so_titulos_do_cargo", True):
                fora = [i for i in novos if li.CARTOES.get(i) and
                        not titulo_combina(li.CARTOES[i].split("\n")[0], b.cargo)]
                if fora:
                    self.log(f"  {len(fora)} vaga(s) fora do cargo ignoradas")
                novos = [i for i in novos if i not in fora]
            self.log(f"  página {pagina + 1}: {len(ids)} vagas ({len(novos)} novas)")
            if not ids:
                return
            for job_id in novos:
                if self.deve_parar() or self.limite_atingido():
                    return
                if not self.hist.reservar(job_id, self.nome):
                    continue
                try:
                    self.processar_vaga(job_id, b, feitos)
                    li.limpar_tela(self.drv, self.log)
                except Exception as e:
                    if not self._reabrir_se_caiu(e):
                        raise
                lo, hi = (self.cfg.get("pausa_entre_vagas_seg") or [8, 20])[:2]
                time.sleep(random.uniform(float(lo), float(hi)))
            if len(ids) < 25:
                return

    def processar_vaga(self, job_id: str, b: li.Busca, feitos: set):
        v = li.abrir_vaga(self.drv, job_id)
        if not v.titulo:
            li.salvar_pagina(self.drv, self.pastas.logs, f"vaga_{job_id}")
        base = dict(id=v.id, titulo=v.titulo, empresa=v.empresa, local=v.local, link=v.link, robo=self.nome)
        if v.ja_candidatou:
            self.hist.registrar(status="já candidatado", **base)
            feitos.add(job_id)
            return
        if not v.simplificada:
            return
        if self.cfg.get("so_titulos_do_cargo", True) and v.titulo and not titulo_combina(v.titulo, b.cargo):
            self.log(f"  pulando (fora do cargo): {v.titulo}")
            return
        if b.modelos == ["Remoto"]:
            topo = v.extras.get("texto_topo", "")[:400]
            if li.tem(topo, "presencial", "hibrido", "on-site", "hybrid") and not li.tem(topo, "remoto", "remote"):
                self.log(f"  pulando (não é remota): {v.titulo} · {v.local}")
                return
        if b.so_a_cidade and not li.na_cidade(v, b.so_a_cidade):
            self.log(f"  pulando (outra cidade: {v.local}): {v.titulo}")
            return
        motivo = self.evitar(v)
        if motivo:
            self.log(f"  pulando ({motivo}): {v.titulo} · {v.empresa}")
            self.hist.registrar(status="pulada", detalhe=motivo, **base)
            return
        self.log(f"→ {v.titulo} · {v.empresa} · {v.local}")
        self.assistente.relatorio.nova_vaga(v.titulo, v.empresa, v.link, v.id)
        modal = li.abrir_candidatura(self.drv)
        if modal is None:
            li.salvar_pagina(self.drv, self.pastas.logs, f"sem_formulario_{job_id}")
            if li.conta_restringida(self.drv):
                self.log("O LinkedIn limitou as candidaturas desta conta por hoje. Parando este robô.")
                self.enviadas = 10 ** 6
            self.assistente.relatorio.fim_vaga("falhou", "não abriu o formulário")
            self.hist.registrar(status="falhou", detalhe="não abriu o formulário", **base)
            return
        f = Formulario(self.drv, modal, self.assistente, v.descricao, self.cfg.get("curriculo", ""),
                       self.cfg.get("carta_apresentacao_arquivo", ""), self.log)
        try:
            status, detalhe = f.executar(self.teste)
        except Exception as e:
            status, detalhe = "erro", f"{type(e).__name__}: {e}"[:200]
        if status in ("erro", "travou"):
            li.salvar_pagina(self.drv, self.pastas.logs, f"formulario_{job_id}")
        if status != "enviada":
            descartar(self.drv)
        rotulos = {"enviada": "enviada", "teste": "teste (não enviada)", "travou": "pulada", "erro": "falhou"}
        self.assistente.relatorio.fim_vaga(rotulos[status], detalhe)
        self.hist.registrar(status=rotulos[status], detalhe=detalhe, curriculo=f.curriculo_anexado, **base)
        if status in ("enviada", "teste"):
            self.enviadas += 1
            if status == "enviada":
                feitos.add(job_id)
            self.log(f"  ✅ {'ENVIADA' if status == 'enviada' else 'testada (não enviada)'} ({self.enviadas})")
        else:
            self.log(f"  ⏭ não enviada: {detalhe}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--robo", default="1")
    ap.add_argument("--buscas", required=True, help="arquivo JSON com as buscas deste robô")
    ap.add_argument("--teste", action="store_true")
    a = ap.parse_args(argv)
    pastas = Pastas()
    with open(a.buscas, encoding="utf-8") as f:
        buscas = [li.Busca(**b) for b in json.load(f)]
    robo = Robo(f"robo{a.robo}", buscas, ler_config(pastas), pastas, a.teste)
    sys.exit(robo.rodar())


if __name__ == "__main__":
    main()
