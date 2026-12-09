'''
Várias pessoas no mesmo app, sem apagar nada.

Cada pessoa tem a própria pasta em dados/pessoas/<id>/ com perfil, login,
currículo, respostas salvas, histórico e o Chrome com o login do LinkedIn dela.
A pessoa em uso fica anotada em dados/pessoa_ativa.txt.
'''

import json
import os
import re
import shutil
import unicodedata

from . import config

BASE = os.environ.get("CANDIDATURA_BASE") or os.path.join(config.RAIZ, "dados")
PESSOAS = os.path.join(BASE, "pessoas")
ATIVA = os.path.join(BASE, "pessoa_ativa.txt")


def _slug(nome: str) -> str:
    t = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()
    return t[:40] or "pessoa"


def migrar():
    '''Versão antiga guardava tudo direto em dados/: move para dados/pessoas/<nome>/.'''
    if not os.path.isdir(BASE):
        return
    soltos = [n for n in os.listdir(BASE) if n not in ("pessoas", "pessoa_ativa.txt")]
    if not soltos or not any(n in soltos for n in ("perfil.json", "config.json", "respostas_salvas.json", "historico.csv")):
        return
    nome = "pessoa"
    try:
        with open(os.path.join(BASE, "perfil.json"), encoding="utf-8") as f:
            nome = json.load(f).get("nome_completo") or nome
    except (OSError, ValueError):
        pass
    destino = os.path.join(PESSOAS, _slug(nome))
    os.makedirs(destino, exist_ok=True)
    for n in soltos:
        try:
            shutil.move(os.path.join(BASE, n), os.path.join(destino, n))
        except (OSError, shutil.Error):
            pass
    # Caminho do currículo apontava para a pasta antiga
    cfg_path = os.path.join(destino, "config.json")
    try:
        with open(cfg_path, encoding="utf-8") as f:
            cfg = json.load(f)
        cv = cfg.get("curriculo") or ""
        if cv and not os.path.exists(cv):
            novo = os.path.join(destino, "curriculo", os.path.basename(cv))
            if os.path.exists(novo):
                cfg["curriculo"] = novo
                with open(cfg_path, "w", encoding="utf-8") as f:
                    json.dump(cfg, f, ensure_ascii=False, indent=2)
    except (OSError, ValueError):
        pass
    definir_ativa(os.path.basename(destino))


def listar() -> list[dict]:
    if not os.path.isdir(PESSOAS):
        return []
    saida = []
    for pid in sorted(os.listdir(PESSOAS)):
        pasta = os.path.join(PESSOAS, pid)
        if not os.path.isdir(pasta):
            continue
        nome = pid
        try:
            with open(os.path.join(pasta, "nome.txt"), encoding="utf-8") as f:
                nome = f.read().strip() or pid
        except OSError:
            pass
        try:
            with open(os.path.join(pasta, "perfil.json"), encoding="utf-8") as f:
                nome = json.load(f).get("nome_completo") or nome
        except (OSError, ValueError):
            pass
        saida.append({"id": pid, "nome": nome})
    return saida


def ativa() -> str:
    try:
        with open(ATIVA, encoding="utf-8") as f:
            pid = f.read().strip()
        if pid and os.path.isdir(os.path.join(PESSOAS, pid)):
            return pid
    except OSError:
        pass
    existentes = listar()
    if existentes:
        definir_ativa(existentes[0]["id"])
        return existentes[0]["id"]
    return criar("Pessoa 1")


def definir_ativa(pid: str):
    os.makedirs(BASE, exist_ok=True)
    with open(ATIVA, "w", encoding="utf-8") as f:
        f.write(pid)


def criar(nome: str) -> str:
    base = _slug(nome)
    pid, n = base, 2
    while os.path.exists(os.path.join(PESSOAS, pid)):
        pid, n = f"{base}-{n}", n + 1
    config.Pastas(os.path.join(PESSOAS, pid)).criar()
    with open(os.path.join(PESSOAS, pid, "nome.txt"), "w", encoding="utf-8") as f:
        f.write(nome)
    definir_ativa(pid)
    return pid


def pasta(pid: str | None = None) -> str:
    return os.path.join(PESSOAS, pid or ativa())


def remover(pid: str) -> bool:
    caminho = os.path.join(PESSOAS, pid)
    if not os.path.isdir(caminho):
        return False
    shutil.rmtree(caminho, ignore_errors=True)
    if not os.path.exists(caminho):
        try:
            os.remove(ATIVA)
        except OSError:
            pass
        return True
    return False
