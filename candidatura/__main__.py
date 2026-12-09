'''
ABRIR CANDIDATURA BR:  python -m candidatura

1. Liga o Ollama (e baixa o modelo na primeira vez).
2. Abre o painel no navegador.
   - Primeira vez: abre "Meu perfil", com perguntas simples.
   - Depois: abre o Início, com o botão de iniciar as candidaturas.
Feche esta janela (ou Ctrl+C) para encerrar tudo.
'''

import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

from .config import Pastas, ler_config, perfil_existe

VERDE, AMARELO, FIM = "\033[92m", "\033[93m", "\033[0m"
if os.name == "nt":
    os.system("")


def ok(m): print(f"{VERDE}✔{FIM} {m}", flush=True)
def aviso(m): print(f"{AMARELO}!{FIM} {m}", flush=True)


def _ollama_tags(url):
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=3) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def preparar_ollama(cfg):
    if not cfg.get("usar_agente_ollama", True):
        return
    tags = _ollama_tags(cfg["ollama_url"])
    exe = shutil.which("ollama")
    if tags is None:
        if not exe:
            aviso("Ollama não está instalado. Instale em https://ollama.com e rode de novo.")
            aviso("Sem ele, as perguntas que o seu perfil não cobre ficam pendentes na tela.")
            return
        print("  Ligando o Ollama...", flush=True)
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        for _ in range(30):
            time.sleep(1)
            tags = _ollama_tags(cfg["ollama_url"])
            if tags is not None:
                break
        if tags is None:
            aviso("O Ollama não respondeu. Sigo sem o agente.")
            return
    nomes = {m.get("name", "") for m in tags.get("models", [])}
    modelo = cfg["ollama_modelo"]
    if modelo not in nomes and not any(n.split(":")[0] == modelo.split(":")[0] for n in nomes) and exe:
        print(f"  Baixando o modelo {modelo} (só na primeira vez; alguns GB, pode demorar)...", flush=True)
        subprocess.call([exe, "pull", modelo])
    ok(f"Agente Ollama pronto ({modelo})")


def porta_livre(preferida=5000) -> int:
    for porta in (preferida, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", porta))
                return s.getsockname()[1]
            except OSError:
                continue
    return preferida


def main():
    print("\n================ Candidatura BR ================\n", flush=True)
    pastas = Pastas()
    pastas.criar()
    cfg = ler_config(pastas)
    preparar_ollama(cfg)

    from .painel.app import criar_app
    app = criar_app()   # várias pessoas: troca pela tela Início
    porta = int(os.environ.get("PORT") or porta_livre(5000))
    url = f"http://127.0.0.1:{porta}/" + ("" if perfil_existe(pastas) else "perfil")
    if os.environ.get("CANDIDATURA_SEM_NAVEGADOR") != "1":
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    ok(f"Painel aberto em {url}")
    print("\nDeixe esta janela aberta enquanto usa o app. Para fechar tudo: feche a janela ou aperte Ctrl+C.\n", flush=True)
    import logging
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    try:
        app.run(host="127.0.0.1", port=porta, debug=False, use_reloader=False)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    sys.exit(main())
