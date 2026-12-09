'''
Escolhe, entre as opções de um <select> ou de botões de rádio, a que carrega
honestamente uma resposta. Retorna o TEXTO exato da opção, ou None.

Regra de ouro: na dúvida, None. Uma opção chutada vira resposta enviada a um
recrutador de verdade.
'''

from .texto import normalizar, tem, eh_sim, eh_nao, faixa, numeros

_VAZIAS = {"", "select an option", "selecione", "selecione uma opcao", "escolha", "--"}

RECUSA = ("prefiro nao informar", "prefiro nao responder", "prefiro nao dizer", "nao desejo informar",
          "nao desejo responder", "nao quero informar", "nao declarar", "prefer not to say",
          "prefer not to answer", "decline", "i don't wish to answer", "do not wish to answer", "rather not say")

# Níveis de idioma/conhecimento: 0 nenhum .. 5 nativo
NIVEIS = [
    (0, ("nenhum", "nao possuo", "nao tenho", "none", "no knowledge", "sem conhecimento")),
    (1, ("basico", "iniciante", "elementar", "basic", "beginner", "elementary", "a1", "a2")),
    (2, ("intermediario", "intermediate", "b1", "b2", "conversacao")),
    (3, ("avancado", "advanced", "c1", "profissional", "professional", "professional working")),
    (4, ("fluente", "fluent", "c2", "full professional")),
    (5, ("nativo", "native", "lingua materna", "bilingue", "bilingual")),
]

# Escolaridade: posição na escala
ESCOLARIDADE = [
    (1, ("fundamental incompleto",)),
    (2, ("fundamental completo",)),
    (3, ("medio incompleto", "ensino medio incompleto")),
    (4, ("medio completo", "ensino medio completo", "ensino medio", "high school")),
    (5, ("tecnico", "curso tecnico", "technical")),
    (6, ("superior incompleto", "superior cursando", "cursando superior", "graduacao incompleta",
         "graduacao em andamento", "tecnologo cursando", "some college")),
    (7, ("superior completo", "graduacao completa", "graduado", "bacharelado", "licenciatura",
         "tecnologo", "ensino superior", "graduacao", "bachelor", "bachelor's", "college degree")),
    (8, ("pos graduacao", "pos-graduacao", "especializacao", "mba", "postgraduate")),
    (9, ("mestrado", "master", "masters", "master's")),
    (10, ("doutorado", "phd", "doctorate", "pos doutorado")),
]


def nivel(texto) -> int | None:
    t = normalizar(texto)
    for n, termos in sorted(NIVEIS, reverse=True):
        if tem(t, *termos):
            return n
    return None


def escolaridade(texto) -> int | None:
    t = normalizar(texto)
    # Termo mais longo primeiro: "pos-graduacao" antes de "graduacao", "superior incompleto" antes de "superior"
    termos = sorted(((termo, n) for n, ts in ESCOLARIDADE for termo in ts), key=lambda x: -len(x[0]))
    for termo, n in termos:
        if tem(t, termo):
            return n
    return None


def uteis(opcoes) -> list[str]:
    return [o for o in (opcoes or []) if normalizar(o) not in _VAZIAS]


def escolher(resposta, opcoes, tipo: str = "texto") -> str | None:
    '''
    `tipo` ajuda a interpretar a resposta:
      "texto"   - casa por igualdade/palavra inteira (padrão)
      "sim_nao" - Sim/Não <-> Yes/No
      "recusa"  - "Prefiro não informar" e sinônimos
      "nivel"   - Básico/Intermediário/... nunca ESCOLHE um nível acima do seu
      "numero"  - valor numérico dentro de uma faixa ("R$ 3.001 a 5.000", "3 a 5 anos")
      "escolaridade"
    '''
    ops = uteis(opcoes)
    if resposta is None or resposta == "" or not ops:
        return None
    r = normalizar(resposta)

    # 1. Igualdade exata (sem acento/caixa)
    for o in ops:
        if normalizar(o) == r:
            return o

    if tipo == "recusa" or tem(r, *RECUSA):
        for o in ops:
            if tem(o, *RECUSA):
                return o
        return None

    if tipo == "sim_nao" or eh_sim(r) or eh_nao(r):
        quer_sim = eh_sim(r)
        for o in ops:
            if (quer_sim and eh_sim(o)) or (not quer_sim and eh_nao(o)):
                return o
        # Opções descritivas: "Sim, tenho" / "Não possuo"
        for o in ops:
            on = normalizar(o)
            primeira = on.split(" ")[0].strip(",.;:")
            if quer_sim and primeira in ("sim", "yes"):
                return o
            if not quer_sim and primeira in ("nao", "no"):
                return o
        return None

    if tipo == "nivel":
        alvo = nivel(r)
        if alvo is None:
            return None
        com_nivel = [(nivel(o), o) for o in ops]
        com_nivel = [(n, o) for n, o in com_nivel if n is not None]
        exatos = [o for n, o in com_nivel if n == alvo]
        if exatos:
            return exatos[0]
        abaixo = [(n, o) for n, o in com_nivel if n < alvo]   # nunca exagerar
        return max(abaixo)[1] if abaixo else None

    if tipo == "escolaridade":
        alvo = escolaridade(r)
        if alvo is None:
            return None
        com = [(escolaridade(o), o) for o in ops]
        com = [(n, o) for n, o in com if n is not None]
        exatos = [o for n, o in com if n == alvo]
        if exatos:
            return exatos[0]
        abaixo = [(n, o) for n, o in com if n < alvo]
        return max(abaixo)[1] if abaixo else None

    if tipo == "numero":
        ns = numeros(r)
        if not ns:
            return None
        v = ns[0]
        for o in ops:
            f = faixa(o)
            if f and f[0] <= v <= f[1]:
                return o
        return None

    # 2. Palavra inteira em qualquer direção ("Remoto" <-> "100% Remoto")
    candidatos = [o for o in ops if tem(o, r) or tem(r, normalizar(o))]
    if len(candidatos) == 1:
        return candidatos[0]
    return None
