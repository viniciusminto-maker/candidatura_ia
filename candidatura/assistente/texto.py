'''
Utilitários de texto para perguntas em português (e inglês).

Tudo é comparado SEM acento e em minúsculas, e sempre por palavra inteira:
"PJ" não casa com "PJota", "cor" não casa com "corrente".
'''

import re
import unicodedata


def normalizar(texto) -> str:
    '''"Pretensão  Salarial?" -> "pretensao salarial?"'''
    if texto is None:
        return ""
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip().lower()


def tem(texto: str, *termos: str) -> bool:
    '''True se QUALQUER termo aparece em `texto` como palavra/expressão inteira.'''
    return achar(texto, *termos) is not None


def achar(texto: str, *termos: str) -> str | None:
    '''Primeiro termo que aparece em `texto` como palavra inteira, ou None.'''
    alvo = normalizar(texto)
    for termo in termos:
        t = normalizar(termo)
        if not t:
            continue
        esq = r"(?<!\w)" if (t[0].isalnum() or t[0] == "_") else ""
        dir_ = r"(?!\w)" if (t[-1].isalnum() or t[-1] == "_") else ""
        if re.search(esq + re.escape(t) + dir_, alvo):
            return termo
    return None


# ----------------------------------------------------------------- Sim / Não
SIM = "Sim"
NAO = "Não"
_SIM = {"sim", "yes", "s", "y", "true", "verdadeiro"}
_NAO = {"nao", "no", "n", "false", "falso"}


def eh_sim(texto) -> bool:
    return normalizar(texto).strip(" .!") in _SIM


def eh_nao(texto) -> bool:
    return normalizar(texto).strip(" .!") in _NAO


def opcoes_sim_nao(opcoes) -> bool:
    '''As opções são só Sim/Não (Yes/No)?'''
    if not opcoes:
        return False
    uteis = [o for o in opcoes if normalizar(o) not in ("", "select an option", "selecione", "selecione uma opcao")]
    return bool(uteis) and len(uteis) <= 3 and all(eh_sim(o) or eh_nao(o) for o in uteis) \
        and any(eh_sim(o) for o in uteis) and any(eh_nao(o) for o in uteis)


_ABRE_SIM_NAO = (
    "voce ", "vc ", "possui", "tem ", "tens", "aceita", "aceitaria", "esta ", "estaria",
    "ja ", "pode ", "poderia", "e ", "eh ", "seria", "costuma", "concorda", "gostaria",
    "trabalha", "reside", "mora", "do you", "are you", "have you", "can you", "will you",
    "would you", "is ", "did you", "were you",
)
_ABERTA = ("qual", "quais", "quanto", "quantos", "quantas", "quando", "onde", "como ", "por que",
           "porque", "informe", "descreva", "selecione", "escolha", "cite", "liste", "conte",
           "what", "which", "how ", "when", "where", "why", "please describe", "enter")


def parece_sim_nao(label: str) -> bool:
    '''Heurística p/ campos de texto: "Possui CNH?" é Sim/Não; "Qual sua CNH?" não é.'''
    t = normalizar(label)
    if any(t.startswith(a) for a in _ABERTA) or tem(t, "qual", "quais", "quanto", "quantos", "quantas"):
        return False
    return any(t.startswith(a) for a in _ABRE_SIM_NAO)


# ------------------------------------------------------------------- números
def numeros(texto) -> list[float]:
    '''
    Extrai valores de "R$ 3.500,00", "5 mil", "7k", "1 a 2 anos", "10.000".
    Ponto como milhar e vírgula como decimal (padrão BR).
    '''
    t = normalizar(texto)
    vals = []
    for m in re.finditer(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?\s*(mil|k)?(?!\w)", t):
        inteiro = m.group(1).replace(".", "")
        v = float(inteiro + ("." + m.group(2) if m.group(2) else ""))
        if m.group(3):
            v *= 1000
        vals.append(v)
    return vals


def faixa(opcao: str) -> tuple[float, float] | None:
    '''
    "R$ 3.001 a R$ 5.000" -> (3001, 5000); "Até 3 mil" -> (0, 3000);
    "Acima de 10.000" / "Mais de 5 anos" -> (10000, inf); "3 anos" -> (3, 3).
    '''
    t = normalizar(opcao)
    ns = numeros(t)
    if not ns:
        if tem(t, "menos de 1 ano", "less than 1 year", "sem experiencia", "nenhuma", "none"):
            return (0, 0.99)
        return None
    if tem(t, "ate", "menos de", "abaixo de", "inferior a", "up to", "less than", "below", "under"):
        return (0, ns[0] - (0.01 if tem(t, "menos de", "abaixo de", "less than", "below", "under") else 0))
    if tem(t, "acima de", "mais de", "superior a", "a partir de", "above", "more than", "over") or t.rstrip().endswith("+"):
        return (ns[0] + (0.01 if tem(t, "acima de", "mais de", "superior a", "above", "more than", "over") else 0), float("inf"))
    if len(ns) >= 2:
        return (min(ns[0], ns[1]), max(ns[0], ns[1]))
    return (ns[0], ns[0])


# ------------------------------------------------------------- idioma da pergunta
_PT = ("voce", "voces", "possui", "qual", "quais", "quantos", "quantas", "sua", "seu", "seus", "suas", "nao",
       "sim", "anos", "experiencia", "nivel", "pretensao", "salario", "salarial", "disponibilidade", "trabalhar",
       "trabalho", "esta", "tem", "aceita", "cidade", "estado", "telefone", "celular", "nome", "sobrenome",
       "endereco", "conhecimento", "ingles", "espanhol", "escolaridade", "formacao", "curso", "vaga", "empresa",
       "como", "onde", "quando", "para", "com", "uma", "um", "dos", "das", "pelo", "pela", "cnh", "cpf", "cep",
       "pcd", "deficiencia", "raca", "genero", "regime", "contratacao", "remoto", "hibrido", "presencial",
       "mudanca", "viagens", "inicio", "aviso", "previo", "indicacao", "soube", "atualmente", "portfolio")
_EN = ("you", "your", "have", "what", "how", "many", "years", "are", "do", "the", "of", "with", "in", "will",
       "would", "experience", "salary", "authorized", "work", "please", "is", "can", "which", "level", "city")


def parece_portugues(label: str) -> bool:
    '''"Quantos anos de experiência?" -> True; "How many years of experience?" -> False.'''
    if not label:
        return False
    if re.search(r"[ãõçáéíóúâêôà]", str(label).lower()):
        return True
    palavras = re.findall(r"[a-z]+", normalizar(label))
    pt = sum(1 for p in palavras if p in _PT)
    en = sum(1 for p in palavras if p in _EN)
    return pt > en or (pt >= 1 and en == 0)
