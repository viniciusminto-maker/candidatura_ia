'''
Painel do app (abre no navegador): Início, Meu perfil e Respostas salvas.
Só escuta em 127.0.0.1: ninguém de fora do seu computador acessa.
'''

import glob
import json
import os
import urllib.request

from flask import Flask, jsonify, render_template, request, send_from_directory
from werkzeug.utils import secure_filename

from ..assistente.memoria import Memoria
from ..config import PADRAO, Pastas, ler_config, ler_perfil, perfil_existe, pronto_para_rodar, salvar_config, salvar_perfil
from ..robo.historico import Historico
from ..robo.orquestrador import Orquestrador

SENHA_OCULTA = "********"


def criar_app(pastas: Pastas | None = None, orquestrador: Orquestrador | None = None) -> Flask:
    '''Com `pastas`: uma pessoa fixa (testes). Sem: várias pessoas, troca pela tela.'''
    from .. import pessoas
    fixo = pastas is not None
    estado = {"pastas": pastas or Pastas()}
    estado["pastas"].criar()
    estado["orq"] = orquestrador or Orquestrador(estado["pastas"])

    def P() -> Pastas:
        return estado["pastas"]

    def O() -> Orquestrador:
        return estado["orq"]

    def trocar_pessoa(pid: str):
        estado["pastas"] = Pastas(pessoas.pasta(pid))
        estado["pastas"].criar()
        estado["orq"] = Orquestrador(estado["pastas"])

    app = Flask(__name__, template_folder="templates")
    app.config["JSON_AS_ASCII"] = False

    # ---------------------------------------------------------------- pessoas
    @app.get("/api/pessoas")
    def api_pessoas():
        if fixo:
            return jsonify({"ativa": "", "pessoas": [], "fixo": True})
        return jsonify({"ativa": os.path.basename(P().raiz), "pessoas": pessoas.listar()})

    @app.post("/api/pessoas/nova")
    def api_pessoas_nova():
        if fixo:
            return jsonify({"ok": False, "erro": "Indisponível."}), 400
        if O().rodando:
            return jsonify({"ok": False, "erro": "Pare os robôs antes de trocar de pessoa."}), 400
        nome = str((request.get_json(silent=True) or {}).get("nome", "")).strip()
        if not nome:
            return jsonify({"ok": False, "erro": "Digite o nome da pessoa."}), 400
        pid = pessoas.criar(nome)
        trocar_pessoa(pid)
        return jsonify({"ok": True, "id": pid})

    @app.post("/api/pessoas/ativar")
    def api_pessoas_ativar():
        if fixo:
            return jsonify({"ok": False, "erro": "Indisponível."}), 400
        if O().rodando:
            return jsonify({"ok": False, "erro": "Pare os robôs antes de trocar de pessoa."}), 400
        pid = str((request.get_json(silent=True) or {}).get("id", ""))
        if pid not in [x["id"] for x in pessoas.listar()]:
            return jsonify({"ok": False, "erro": "Pessoa não encontrada."}), 404
        pessoas.definir_ativa(pid)
        trocar_pessoa(pid)
        return jsonify({"ok": True})

    def memoria():
        return Memoria(P().respostas)

    # ---------------------------------------------------------------- telas
    @app.get("/")
    def inicio():
        return render_template("inicio.html")

    @app.get("/perfil")
    def perfil():
        return render_template("perfil.html")

    @app.get("/respostas")
    def respostas():
        return render_template("respostas.html")

    @app.get("/relatorios/<path:nome>")
    def relatorio(nome):
        return send_from_directory(P().relatorios, nome)

    # ---------------------------------------------------------------- perfil
    @app.get("/api/perfil")
    def api_perfil():
        cfg = ler_config(P())
        publico = {k: cfg[k] for k in PADRAO}
        publico["linkedin_senha"] = SENHA_OCULTA if cfg.get("linkedin_senha") else ""
        curriculo = cfg.get("curriculo") or ""
        return jsonify({"perfil": ler_perfil(P()), "config": publico, "existe": perfil_existe(P()),
                        "curriculo_nome": os.path.basename(curriculo) if curriculo and os.path.exists(curriculo) else ""})

    @app.post("/api/perfil")
    def api_perfil_salvar():
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return jsonify({"ok": False, "erro": "Formato inválido."}), 400
        de_config, de_perfil = {}, {}
        for k, v in dados.items():
            if k in PADRAO:
                if k == "linkedin_senha" and (not v or v == SENHA_OCULTA):
                    continue
                if k == "cargos_buscados" and isinstance(v, str):
                    v = [x.strip() for x in v.split(",") if x.strip()]
                if k == "robos_em_paralelo":
                    v = max(1, min(5, int(v or 1)))
                if k == "raio_km":
                    v = int(v or 0)
                de_config[k] = v
            elif not k.startswith("_"):
                de_perfil[k] = v
        if de_config:
            salvar_config(de_config, P())
        if de_perfil or not perfil_existe(P()):
            salvar_perfil(de_perfil, P())
        return jsonify({"ok": True})

    @app.post("/api/curriculo")
    def api_curriculo():
        arq = request.files.get("arquivo")
        if not arq or not arq.filename:
            return jsonify({"ok": False, "erro": "Escolha um arquivo."}), 400
        if not arq.filename.lower().endswith((".pdf", ".doc", ".docx")):
            return jsonify({"ok": False, "erro": "Envie o currículo em PDF (ou Word)."}), 400
        nome = secure_filename(arq.filename) or "curriculo.pdf"
        destino = os.path.join(P().curriculos, nome)
        arq.save(destino)
        salvar_config({"curriculo": destino}, P())
        return jsonify({"ok": True, "nome": nome})

    # ------------------------------------------------------------ respostas
    @app.get("/api/respostas")
    def api_respostas():
        return jsonify(memoria().listar())

    @app.post("/api/respostas/editar")
    def api_respostas_editar():
        d = request.get_json(silent=True) or {}
        resposta = str(d.get("resposta", "")).strip()
        if not resposta:
            return jsonify({"ok": False, "erro": "A resposta não pode ficar vazia. Para remover, use Excluir."}), 400
        item = memoria().editar(d.get("chave", ""), resposta)
        if item is None:
            return jsonify({"ok": False, "erro": "Pergunta não encontrada."}), 404
        return jsonify({"ok": True, "item": dict(item, chave=d.get("chave"))})

    @app.post("/api/respostas/novo")
    def api_respostas_novo():
        d = request.get_json(silent=True) or {}
        pergunta, resposta = str(d.get("pergunta", "")).strip(), str(d.get("resposta", "")).strip()
        if not pergunta or not resposta:
            return jsonify({"ok": False, "erro": "Preencha a pergunta e a resposta."}), 400
        m = memoria()
        m.salvar(pergunta, resposta, "texto", None, "tela")
        return jsonify({"ok": True, "chave": m.chave(pergunta)})

    @app.post("/api/respostas/remover")
    def api_respostas_remover():
        ok = memoria().remover((request.get_json(silent=True) or {}).get("chave", ""))
        return jsonify({"ok": ok}), (200 if ok else 404)

    # ----------------------------------------------------------------- robôs
    @app.post("/api/iniciar")
    def api_iniciar():
        d = request.get_json(silent=True) or {}
        falta = pronto_para_rodar(ler_config(P()), P())
        if falta:
            return jsonify({"ok": False, "erro": "Falta: " + "; ".join(falta) + "."}), 400
        return jsonify(O().iniciar(d.get("robos"), bool(d.get("teste"))))

    @app.post("/api/parar")
    def api_parar():
        return jsonify(O().parar())

    @app.get("/api/status")
    def api_status():
        s = O().status()
        s["log"] = O().log(300)
        return jsonify(s)

    @app.post("/api/limpar")
    def api_limpar():
        '''Limpa dados para uma nova execução (mesmas opções do LIMPAR DADOS.bat).'''
        import shutil
        if O().rodando:
            return jsonify({"ok": False, "erro": "Pare os robôs antes de limpar."}), 400
        modo = (request.get_json(silent=True) or {}).get("modo", "execucao")
        feito = []
        if modo in ("execucao", "historico"):
            for pasta in (P().logs, P().relatorios, P().reservas):
                shutil.rmtree(pasta, ignore_errors=True)
            for nome in os.listdir(P().raiz):
                if nome.startswith(".buscas_robo") or nome == "PARAR" or nome.endswith((".tmp", ".lock")):
                    try:
                        os.remove(os.path.join(P().raiz, nome))
                    except OSError:
                        pass
            P().criar()
            feito.append("logs, relatórios e travas")
        if modo == "historico" and os.path.exists(P().historico):
            os.remove(P().historico)
            feito.append("histórico de candidaturas")
        if modo == "pessoa":
            # Nova pessoa: apaga TUDO que é da pessoa (perfil, login, currículo, respostas, histórico,
            # Chrome com o login do LinkedIn) e volta às configurações de fábrica.
            for nome in os.listdir(P().raiz):
                caminho = os.path.join(P().raiz, nome)
                if os.path.isdir(caminho):
                    shutil.rmtree(caminho, ignore_errors=True)
                else:
                    try:
                        os.remove(caminho)
                    except OSError:
                        pass
            P().criar()
            restou = [n for n in os.listdir(P().perfis_chrome)]
            feito.append("todos os dados da pessoa")
            if restou:
                return jsonify({"ok": True, "limpo": feito, "aviso": "Feche as janelas do Chrome dos robôs e limpe de novo "
                                                                    "para apagar o login do LinkedIn."})
        if modo == "respostas" and os.path.exists(P().respostas):
            os.remove(P().respostas)
            feito.append("respostas salvas")
        return jsonify({"ok": True, "limpo": feito})

    @app.get("/api/historico")
    def api_historico():
        return jsonify(Historico(P().historico, P().reservas).ler(300))

    @app.get("/api/resumo")
    def api_resumo():
        cfg = ler_config(P())
        hist = Historico(P().historico, P().reservas).ler(100000)
        itens = memoria().listar()
        rels = sorted(glob.glob(os.path.join(P().relatorios, "relatorio_*.html")), key=os.path.getmtime)
        curriculo = cfg.get("curriculo") or ""
        return jsonify({
            "enviadas": sum(1 for h in hist if h.get("status") == "enviada"),
            "pendentes": sum(1 for i in itens if i.get("origem") == "pendente"),
            "revisar": sum(1 for i in itens if i.get("revisar") and i.get("origem") == "agente"),
            "respostas": len(itens),
            "perfil_ok": perfil_existe(P()),
            "login_ok": bool(cfg.get("linkedin_email") and cfg.get("linkedin_senha")),
            "busca_ok": bool(cfg.get("cargos_buscados")),
            "busca": {"cargos": cfg.get("cargos_buscados"), "cidade": cfg.get("cidade_busca"),
                      "raio_km": cfg.get("raio_km"), "modelos": cfg.get("modelos_busca")},
            "curriculo": os.path.basename(curriculo) if curriculo and os.path.exists(curriculo) else "",
            "ultimo_relatorio": os.path.basename(rels[-1]) if rels else "",
            "robos_em_paralelo": cfg.get("robos_em_paralelo", 1),
            "ollama": status_ollama(cfg),
            "falta": pronto_para_rodar(cfg, P()),
        })

    return app


def status_ollama(cfg: dict) -> str:
    '''"pronto", "sem_modelo" ou "desligado".'''
    if not cfg.get("usar_agente_ollama", True):
        return "desligado"
    try:
        with urllib.request.urlopen(cfg["ollama_url"].rstrip("/") + "/api/tags", timeout=2) as r:
            nomes = {m.get("name", "") for m in json.loads(r.read().decode("utf-8")).get("models", [])}
    except Exception:
        return "desligado"
    modelo = cfg["ollama_modelo"]
    return "pronto" if modelo in nomes or any(n.split(":")[0] == modelo.split(":")[0] for n in nomes) else "sem_modelo"
