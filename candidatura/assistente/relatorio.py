'''
Relatório final da execução: vagas, cada pergunta e QUEM respondeu
(regra, memória, agente ou você) e o que ficou pendente.

Gera relatorios/relatorio_AAAA-MM-DD_HHMM.html (abre no navegador) e .json.
'''

import html
import json
import os
from collections import Counter
from datetime import datetime

FONTES = {
    "regra": "Regra do perfil",
    "memoria": "Resposta salva",
    "agente": "Agente Ollama",
    "voce": "Você (na hora)",
    "pendente": "Sem resposta",
}


class Relatorio:
    def __init__(self, pasta: str = "relatorios"):
        self.pasta = pasta
        self.inicio = datetime.now()
        self.vagas: list[dict] = []
        self._atual: dict | None = None

    # ------------------------------------------------------------- registro
    def nova_vaga(self, titulo: str = "", empresa: str = "", link: str = "", job_id: str = ""):
        if self._atual is not None and self._atual["status"] == "em andamento":
            self._atual["status"] = "interrompida"
        self._atual = {"titulo": titulo, "empresa": empresa, "link": link, "job_id": job_id,
                       "status": "em andamento", "motivo": "", "perguntas": []}
        self.vagas.append(self._atual)

    def pergunta(self, pergunta: str, resposta, fonte: str, detalhe: str = ""):
        if self._atual is None:
            self.nova_vaga()
        # evita duplicar quando o formulário é varrido mais de uma vez
        for p in self._atual["perguntas"]:
            if p["pergunta"] == pergunta:
                p.update(resposta=resposta, fonte=fonte, detalhe=detalhe)
                return
        self._atual["perguntas"].append({"pergunta": pergunta, "resposta": resposta, "fonte": fonte, "detalhe": detalhe})

    def fim_vaga(self, status: str, motivo: str = ""):
        if self._atual is not None:
            self._atual["status"] = status
            self._atual["motivo"] = motivo
            self._atual = None

    @property
    def vaga_atual(self) -> str:
        if not self._atual:
            return ""
        return " - ".join(x for x in (self._atual.get("titulo"), self._atual.get("empresa")) if x)

    # ---------------------------------------------------------------- saída
    def resumo(self) -> dict:
        status = Counter(v["status"] for v in self.vagas)
        fontes = Counter(p["fonte"] for v in self.vagas for p in v["perguntas"])
        return {"inicio": self.inicio.isoformat(timespec="seconds"),
                "fim": datetime.now().isoformat(timespec="seconds"),
                "vagas": len(self.vagas), "por_status": dict(status), "perguntas_por_fonte": dict(fontes)}

    @classmethod
    def mesclar(cls, arquivos_json: list[str], pasta: str) -> "Relatorio":
        '''Junta os relatórios dos robôs em paralelo num só.'''
        r = cls(pasta)
        inicios = []
        for arq in arquivos_json:
            try:
                with open(arq, encoding="utf-8") as f:
                    dados = json.load(f)
            except (OSError, json.JSONDecodeError):
                continue
            robo = os.path.basename(arq).rsplit("_", 1)[-1].replace(".json", "")
            for v in dados.get("vagas", []):
                v.setdefault("robo", robo)
                r.vagas.append(v)
            inicios.append(dados.get("resumo", {}).get("inicio", ""))
        if any(inicios):
            r.inicio = datetime.fromisoformat(min(i for i in inicios if i))
        return r

    def salvar(self, sufixo: str = "") -> str | None:
        if not self.vagas:
            return None
        os.makedirs(self.pasta, exist_ok=True)
        nome = os.path.join(self.pasta, "relatorio_" + self.inicio.strftime("%Y-%m-%d_%H%M") + (f"_{sufixo}" if sufixo else ""))
        with open(nome + ".json", "w", encoding="utf-8") as f:
            json.dump({"resumo": self.resumo(), "vagas": self.vagas}, f, ensure_ascii=False, indent=2)
        with open(nome + ".html", "w", encoding="utf-8") as f:
            f.write(self._html())
        return nome + ".html"

    def _html(self) -> str:
        e = html.escape
        r = self.resumo()
        pend = [(v, p) for v in self.vagas for p in v["perguntas"] if p["fonte"] == "pendente"]
        cards = "".join(
            f'<div class="card"><b>{n}</b><span>{e(str(k))}</span></div>'
            for k, n in [("Vagas", r["vagas"])] + [(s, n) for s, n in r["por_status"].items()])
        fontes = "".join(f"<li>{e(FONTES.get(k, k))}: <b>{n}</b></li>" for k, n in r["perguntas_por_fonte"].items())
        linhas = []
        for v in self.vagas:
            titulo = e(v["titulo"] or "(sem título)")
            if v.get("link"):
                titulo = f'<a href="{e(v["link"])}" target="_blank" rel="noopener">{titulo}</a>'
            qs = "".join(
                f'<tr class="{e(p["fonte"])}"><td>{e(p["pergunta"])}</td><td>{e(str(p["resposta"] or "—"))}</td>'
                f'<td>{e(FONTES.get(p["fonte"], p["fonte"]))}</td><td>{e(p.get("detalhe") or "")}</td></tr>'
                for p in v["perguntas"]) or '<tr><td colspan="4">Nenhuma pergunta extra.</td></tr>'
            linhas.append(
                f'<details{" open" if any(p["fonte"] == "pendente" for p in v["perguntas"]) else ""}>'
                f'<summary>{titulo} · {e(v["empresa"])}{(" · robô " + e(str(v["robo"]))) if v.get("robo") else ""} <span class="st {e(v["status"])}">{e(v["status"])}</span>'
                f'{(" — " + e(v["motivo"])) if v.get("motivo") else ""}</summary>'
                f'<table><tr><th>Pergunta</th><th>Resposta</th><th>Quem respondeu</th><th>Detalhe</th></tr>{qs}</table></details>')
        pend_html = "".join(f"<li><b>{e(v['empresa'] or v['titulo'])}</b>: {e(p['pergunta'])}</li>" for v, p in pend) \
            or "<li>Nada pendente 🎉</li>"
        return f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">
<title>Relatório de candidaturas</title><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{{font-family:system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#1d1d1f;background:#fafafa}}
h1{{font-size:1.6rem}} .cards{{display:flex;gap:.75rem;flex-wrap:wrap}}
.card{{background:#fff;border:1px solid #e5e5e5;border-radius:10px;padding:.8rem 1.1rem;min-width:110px}}
.card b{{display:block;font-size:1.6rem}} .card span{{color:#666;font-size:.85rem}}
details{{background:#fff;border:1px solid #e5e5e5;border-radius:10px;margin:.6rem 0;padding:.6rem 1rem}}
summary{{cursor:pointer;font-weight:600}} table{{width:100%;border-collapse:collapse;margin-top:.6rem;font-size:.9rem}}
td,th{{text-align:left;padding:.4rem;border-top:1px solid #eee;vertical-align:top}}
tr.pendente td{{background:#fff4f2}} tr.voce td{{background:#f2f7ff}} tr.agente td{{background:#f6f3ff}}
.st{{font-size:.75rem;padding:.1rem .5rem;border-radius:99px;background:#eee;margin-left:.4rem}}
.st.enviada{{background:#dff5e3}} .st.falhou,.st.pulada{{background:#fde2dd}}
</style></head><body>
<h1>Relatório de candidaturas</h1>
<p>{e(r["inicio"].replace("T", " "))} → {e(r["fim"].replace("T", " "))}</p>
<div class="cards">{cards}</div>
<h2>Quem respondeu as perguntas</h2><ul>{fontes or "<li>—</li>"}</ul>
<h2>Pendências para você</h2><ul>{pend_html}</ul>
<p>Responda as pendências na tela <a href="http://127.0.0.1:5000/respostas">Respostas salvas</a> do painel; as próximas vagas já saem com a sua resposta.</p>
<h2>Vagas</h2>{"".join(linhas)}
</body></html>"""
