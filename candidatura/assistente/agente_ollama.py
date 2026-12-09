'''
Agente local (Ollama) que interpreta perguntas que as regras não reconhecem.

Ele recebe: a pergunta, o tipo do campo, as opções, o seu perfil, as respostas
que você já deu antes e um trecho da descrição da vaga. Devolve um JSON:

  {"acao": "responder" | "perguntar_usuario",
   "resposta": "...",            # se acao = responder (texto exato de uma opção, quando houver opções)
   "confianca": 0.0-1.0,
   "motivo": "...",              # por que respondeu assim / o que falta
   "pergunta_para_usuario": "..."} # pergunta curta p/ você, se acao = perguntar_usuario

Ele NUNCA deve inventar fatos. Se o dado não está no perfil nem nas respostas
anteriores, ele pede a você. Tudo roda no seu computador (http://localhost:11434).

Instalar: https://ollama.com  ->  `ollama pull qwen2.5:7b`  (bom em português e JSON)
'''

import json
import urllib.request
import urllib.error

ESQUEMA = {
    "type": "object",
    "properties": {
        "acao": {"type": "string", "enum": ["responder", "perguntar_usuario"]},
        "resposta": {"type": "string"},
        "confianca": {"type": "number"},
        "motivo": {"type": "string"},
        "pergunta_para_usuario": {"type": "string"},
    },
    "required": ["acao", "resposta", "confianca", "motivo", "pergunta_para_usuario"],
}

SISTEMA = """Você é um assistente que preenche formulários de candidatura a vagas de emprego NO LUGAR do candidato.
As respostas serão enviadas a recrutadores reais, então precisam ser VERDADEIRAS.

Regras obrigatórias:
1. Use SOMENTE fatos que estão no PERFIL ou nas RESPOSTAS ANTERIORES do candidato. Nunca invente anos de experiência,
   ferramentas, certificações, cursos, valores, datas, documentos ou empresas.
2. Se o fato necessário não estiver lá, ou se houver qualquer ambiguidade relevante, use acao="perguntar_usuario"
   e escreva em "pergunta_para_usuario" uma pergunta curta e direta em português para o candidato.
3. Dados sensíveis (deficiência, raça/cor, gênero, orientação sexual, religião, saúde, idade, estado civil, filhos)
   só podem ser respondidos com o valor exato do perfil; caso contrário, perguntar_usuario.
4. Caixas de consentimento, termos, LGPD, declarações e certificações: SEMPRE perguntar_usuario.
5. Se houver OPÇÕES, "resposta" deve ser EXATAMENTE o texto de uma das opções (copie igual). Nunca escolha uma opção
   que exagere o nível real do candidato.
6. Campos numéricos (anos, valores, dias): responda só o número, sem texto (ex.: "5", "8000").
7. Campos de texto longo (textarea), como "Por que você quer trabalhar aqui?": escreva em primeira pessoa, no idioma da
   pergunta, até 600 caracteres, usando a descrição da vaga e SOMENTE fatos do perfil. Sem clichês exagerados.
8. "confianca" é sua certeza de que a resposta está correta e é verdadeira (0 a 1). Abaixo de 0.75, prefira perguntar.
9. Responda apenas com o JSON pedido."""


class AgenteOllama:
    def __init__(self, url: str = "http://localhost:11434", modelo: str = "qwen2.5:7b",
                 timeout: float = 120.0, temperatura: float = 0.1):
        self.url = url.rstrip("/")
        self.modelo = modelo
        self.timeout = timeout
        self.temperatura = temperatura
        self._ok: bool | None = None
        self.falhas_seguidas = 0

    # ------------------------------------------------------------------ HTTP
    def _post(self, caminho: str, corpo: dict) -> dict:
        req = urllib.request.Request(self.url + caminho, data=json.dumps(corpo).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def disponivel(self) -> bool:
        '''Ollama está rodando e o modelo está baixado? (checado uma vez)'''
        if self._ok is not None:
            return self._ok
        try:
            req = urllib.request.Request(self.url + "/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=5) as r:
                tags = json.loads(r.read().decode("utf-8"))
            nomes = [m.get("name", "") for m in tags.get("models", []) if m.get("name")]
            base = self.modelo.split(":")[0]
            if self.modelo not in nomes:
                parecido = [n for n in nomes if n.split(":")[0] == base]
                escolhido = (parecido or nomes or [None])[0]
                if escolhido:
                    print(f"[agente] Modelo '{self.modelo}' não está instalado; usando '{escolhido}'.")
                    self.modelo = escolhido
            self._ok = self.modelo in nomes
            if not self._ok:
                print(f"[agente] Nenhum modelo instalado no Ollama. Rode: ollama pull {self.modelo}")
        except (urllib.error.URLError, OSError, ValueError) as e:
            print(f"[agente] Ollama não respondeu em {self.url} ({e}). O agente fica desligado nesta execução.")
            self._ok = False
        return self._ok

    # ---------------------------------------------------------------- prompt
    @staticmethod
    def montar_mensagem(pergunta, tipo_campo, opcoes, perfil, anteriores, descricao_vaga, sugestao=None) -> str:
        perfil_limpo = {k: v for k, v in perfil.items() if v not in ("", None, [], {}) and k not in ("cpf", "rg")}
        partes = [
            f"PERGUNTA DO FORMULÁRIO: {pergunta}",
            f"TIPO DE CAMPO: {tipo_campo}",
            "OPÇÕES: " + (json.dumps(list(opcoes), ensure_ascii=False) if opcoes else "(campo livre)"),
        ]
        if sugestao:
            partes.append(f"PISTA DAS REGRAS (pode estar incompleta): {sugestao}")
        partes += [
            "PERFIL DO CANDIDATO:\n" + json.dumps(perfil_limpo, ensure_ascii=False, indent=1),
            "RESPOSTAS ANTERIORES DO CANDIDATO:\n" + (json.dumps(anteriores, ensure_ascii=False, indent=1) if anteriores else "(nenhuma)"),
            "DESCRIÇÃO DA VAGA (trecho):\n" + ((descricao_vaga or "")[:3000] or "(indisponível)"),
        ]
        return "\n\n".join(partes)

    def interpretar(self, pergunta: str, tipo_campo: str, opcoes, perfil: dict,
                    anteriores=None, descricao_vaga: str | None = None, sugestao: str | None = None) -> dict | None:
        if not self.disponivel():
            return None
        corpo = {
            "model": self.modelo,
            "stream": False,
            "format": ESQUEMA,
            "options": {"temperature": self.temperatura},
            "messages": [
                {"role": "system", "content": SISTEMA},
                {"role": "user", "content": self.montar_mensagem(pergunta, tipo_campo, opcoes, perfil,
                                                                 anteriores, descricao_vaga, sugestao)},
            ],
        }
        try:
            dados = self._post("/api/chat", corpo)
            bruto = dados.get("message", {}).get("content", "")
            self.falhas_seguidas = 0
            return self.validar(json.loads(bruto), opcoes)
        except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError) as e:
            self.falhas_seguidas += 1
            print(f"[agente] Falha ao consultar o Ollama: {e}")
            return None

    @staticmethod
    def validar(r: dict, opcoes) -> dict | None:
        if not isinstance(r, dict) or r.get("acao") not in ("responder", "perguntar_usuario"):
            return None
        try:
            r["confianca"] = max(0.0, min(1.0, float(r.get("confianca", 0))))
        except (TypeError, ValueError):
            r["confianca"] = 0.0
        r["resposta"] = str(r.get("resposta") or "").strip()
        r["motivo"] = str(r.get("motivo") or "").strip()
        r["pergunta_para_usuario"] = str(r.get("pergunta_para_usuario") or "").strip()
        if r["acao"] == "responder" and not r["resposta"]:
            r["acao"] = "perguntar_usuario"
        return r
