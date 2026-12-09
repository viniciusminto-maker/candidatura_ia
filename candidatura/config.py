'''
Configuração do app. Tudo fica na pasta "dados/" (só neste computador):

  dados/config.json            login, busca, robôs, Ollama, currículo
  dados/perfil.json            suas respostas da tela "Meu perfil"
  dados/respostas_salvas.json  respostas padrão (tela "Respostas salvas")
  dados/historico.csv          todas as candidaturas
  dados/relatorios/            relatório de cada execução
  dados/perfis_chrome/         um perfil do Chrome por robô (guarda o login)
  dados/logs/                  o que cada robô fez
'''

import json
import os
import threading
from dataclasses import dataclass, field

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DADOS = os.environ.get("CANDIDATURA_DADOS") or os.path.join(RAIZ, "dados")

PADRAO = {
    # LinkedIn
    "linkedin_email": "",
    "linkedin_senha": "",

    # Busca: candidata-se a TODAS as vagas (candidatura simplificada) dos cargos escolhidos:
    #  - Presencial/Híbrido: na cidade escolhida e região (raio_km)
    #  - Remoto: no Brasil inteiro
    "cargos_buscados": [],            # ex.: ["Analista de Dados", "Desenvolvedor Python"]
    "cidade_busca": "",               # ex.: "Campinas, São Paulo"
    "raio_km": 0,                     # 0 = SÓ a cidade (vagas de outras cidades são puladas); 10, 15, 40, 80 ou 160 km = região
    "modelos_busca": ["Presencial", "Híbrido", "Remoto"],
    "pais_remoto": "Brasil",
    "publicadas_em": "semana",        # "24h", "semana", "mes" ou "qualquer"
    "evitar_palavras": [],            # pula vagas com estas palavras no título/descrição
    "so_titulos_do_cargo": True,      # só vagas cujo título tem a palavra principal do cargo (ex.: "sistemas")
    "evitar_empresas": [],

    # Robôs
    "robos_em_paralelo": 1,
    "max_candidaturas_por_execucao": 50,   # por robô
    "paginas_por_busca": 10,               # 25 vagas por página
    "pausa_entre_vagas_seg": [1, 3],       # pausa aleatória entre vagas
    "intervalo_entre_robos_seg": 45,
    "modo_teste": False,                   # True = preenche tudo e NÃO envia
    "chrome_invisivel": False,             # True = roda o Chrome sem janela

    # Currículo
    "curriculo": "",                  # caminho do PDF (a tela "Meu perfil" preenche)
    "carta_apresentacao_arquivo": "",

    # Agente Ollama (a única IA do app, roda no seu computador)
    "usar_agente_ollama": True,
    "ollama_url": "http://localhost:11434",
    "ollama_modelo": "qwen2.5:7b",
    "ollama_timeout": 20,             # segundos; se o Ollama travar 2x seguidas, a rodada segue sem ele
    "confianca_minima": 0.5,          # abaixo disto o agente não responde (vira pendente)
    "confianca_revisao": 0.75,        # abaixo disto responde, mas marca "revisar" na tela
    "esperar_resposta_seg": 0,        # >0: espera você responder a pendência na tela antes de pular a vaga
}

# raio em km (tela) -> valor que o LinkedIn aceita (milhas)
RAIOS_KM = {0: 0, 10: 5, 15: 10, 40: 25, 80: 50, 160: 100}


@dataclass
class Pastas:
    raiz: str = field(default_factory=lambda: _pasta_padrao())

    @property
    def config(self): return os.path.join(self.raiz, "config.json")
    @property
    def perfil(self): return os.path.join(self.raiz, "perfil.json")
    @property
    def respostas(self): return os.path.join(self.raiz, "respostas_salvas.json")
    @property
    def historico(self): return os.path.join(self.raiz, "historico.csv")
    @property
    def relatorios(self): return os.path.join(self.raiz, "relatorios")
    @property
    def perfis_chrome(self): return os.path.join(self.raiz, "perfis_chrome")
    @property
    def logs(self): return os.path.join(self.raiz, "logs")
    @property
    def curriculos(self): return os.path.join(self.raiz, "curriculo")
    @property
    def reservas(self): return os.path.join(self.raiz, ".reservas")
    @property
    def parar(self): return os.path.join(self.raiz, "PARAR")

    def criar(self):
        for p in (self.raiz, self.relatorios, self.perfis_chrome, self.logs, self.curriculos, self.reservas):
            os.makedirs(p, exist_ok=True)


def _pasta_padrao() -> str:
    '''Robôs e testes recebem a pasta por CANDIDATURA_DADOS; o app usa a pessoa ativa.'''
    if os.environ.get("CANDIDATURA_DADOS"):
        return os.environ["CANDIDATURA_DADOS"]
    from . import pessoas
    pessoas.migrar()
    return pessoas.pasta()


_trava = threading.Lock()


def _ler_json(caminho, padrao):
    try:
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
        return dados if isinstance(dados, dict) else padrao
    except (OSError, json.JSONDecodeError):
        return padrao


def _gravar_json(caminho, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(tmp, caminho)


def ler_config(pastas: Pastas | None = None) -> dict:
    pastas = pastas or Pastas()
    cfg = dict(PADRAO)
    cfg.update(_ler_json(pastas.config, {}))
    return cfg


def salvar_config(mudancas: dict, pastas: Pastas | None = None) -> dict:
    pastas = pastas or Pastas()
    with _trava:
        atual = _ler_json(pastas.config, {})
        for k, v in mudancas.items():
            if k in PADRAO:
                atual[k] = v
        _gravar_json(pastas.config, atual)
    return ler_config(pastas)


def ler_perfil(pastas: Pastas | None = None) -> dict:
    pastas = pastas or Pastas()
    return {k: v for k, v in _ler_json(pastas.perfil, {}).items() if not k.startswith("_")}


def perfil_existe(pastas: Pastas | None = None) -> bool:
    return os.path.exists((pastas or Pastas()).perfil)


def salvar_perfil(mudancas: dict, pastas: Pastas | None = None) -> dict:
    pastas = pastas or Pastas()
    with _trava:
        atual = ler_perfil(pastas)
        atual.update(mudancas)
        _gravar_json(pastas.perfil, atual)
    return atual


def pronto_para_rodar(cfg: dict, pastas: Pastas | None = None) -> list[str]:
    '''O que ainda falta. Lista vazia = pode rodar.'''
    falta = []
    if not perfil_existe(pastas):
        falta.append("Responder o seu perfil")
    if not cfg.get("linkedin_email") or not cfg.get("linkedin_senha"):
        falta.append("Informar o login do LinkedIn")
    if not cfg.get("curriculo") or not os.path.exists(cfg["curriculo"]):
        falta.append("Enviar o currículo")
    if not cfg.get("cargos_buscados"):
        falta.append("Escolher os cargos")
    modelos = cfg.get("modelos_busca") or []
    if not modelos:
        falta.append("Escolher o modelo de trabalho (presencial, híbrido ou remoto)")
    elif any(m in modelos for m in ("Presencial", "Híbrido")) and not cfg.get("cidade_busca"):
        falta.append("Escolher a cidade")
    return falta
