'''
Regras fixas para as perguntas mais comuns em candidaturas no Brasil.

Cada regra olha o rótulo da pergunta (em PT ou EN) e, se reconhecer, devolve
uma `Resposta` tirada do seu perfil (perfil_br.json). Se o perfil não tiver o
dado, a regra devolve `Resposta(valor=None, ...)` e o assistente pergunta a
você em vez de inventar.

A ORDEM das regras importa: as mais específicas vêm primeiro.
'''

from dataclasses import dataclass, field

from .texto import normalizar, tem, achar, parece_sim_nao, opcoes_sim_nao, SIM, NAO, numeros
from . import opcoes as op


@dataclass
class Resposta:
    valor: str | None
    tipo: str = "texto"          # como casar com as opções (ver opcoes.escolher)
    regra: str = ""
    sensivel: bool = False       # dado pessoal sensível (LGPD): nunca deixar a IA chutar
    nota: str = ""               # explicação curta p/ o relatório / pergunta ao usuário


@dataclass
class Contexto:
    label: str                    # original
    t: str                        # normalizado
    tipo_campo: str               # "texto", "textarea", "select", "radio"
    opcoes: list = field(default_factory=list)
    perfil: dict = field(default_factory=dict)

    @property
    def sim_nao(self) -> bool:
        if self.opcoes:
            return opcoes_sim_nao(self.opcoes)
        return self.tipo_campo == "texto" and parece_sim_nao(self.label)

    def p(self, chave, padrao=None):
        v = self.perfil.get(chave, padrao)
        return padrao if v in ("", None) else v


def _sn(b) -> str | None:
    if b is None:
        return None
    return SIM if b else NAO


def _num(v) -> str | None:
    if v in (None, ""):
        return None
    v = float(v)
    return str(int(round(v))) if abs(v - round(v)) < 1e-9 else f"{v:.2f}"


# ===================================================================== regras
# Cada função: (ctx) -> Resposta | None


def r_autorizacao(c: Contexto):
    if tem(c.t, "visto", "visa", "sponsorship", "patrocinio", "sponsor", "patrocinar"):
        return Resposta(_sn(c.p("precisa_visto", False)), "sim_nao", "precisa_visto")
    if tem(c.t, "autorizado a trabalhar", "autorizacao para trabalhar", "autorizacao de trabalho",
           "permissao para trabalhar", "permissao de trabalho", "legally authorized", "authorized to work",
           "eligible to work", "work authorization", "right to work"):
        return Resposta(_sn(c.p("autorizado_trabalhar_brasil", True)), "sim_nao", "autorizado_trabalhar")
    return None


# --- Diversidade (dados sensíveis - LGPD art. 5º, II) ----------------------
def _sensivel(c: Contexto, chave: str, nome: str):
    v = c.p(chave, "Prefiro não informar")
    if c.sim_nao and normalizar(v) in ("sim", "nao"):
        return Resposta(v, "sim_nao", chave, True)
    tipo = "recusa" if tem(v, *op.RECUSA) else "texto"
    return Resposta(v, tipo, chave, True, f"dado sensível ({nome})")


def r_diversidade(c: Contexto):
    t = c.t
    if tem(t, "pcd", "pessoa com deficiencia", "pessoas com deficiencia", "deficiencia", "disability",
           "necessidade especial", "necessidades especiais"):
        if tem(t, "laudo", "cid", "tipo de deficiencia", "qual deficiencia", "adaptacao", "acessibilidade"):
            return Resposta(None, regra="pcd_detalhe", sensivel=True, nota="detalhe sobre deficiência")
        return _sensivel(c, "pcd", "PCD")
    if tem(t, "raca", "etnia", "etnico", "etnico-racial", "autodeclaracao", "autodeclara", "cor da pele",
           "cor/raca", "raca/cor", "race", "ethnicity", "ethnic"):
        return _sensivel(c, "raca_cor", "raça/cor")
    if tem(t, "orientacao sexual", "sexual orientation"):
        return _sensivel(c, "orientacao_sexual", "orientação sexual")
    if tem(t, "lgbt", "lgbtqia", "lgbtqia+", "lgbtqiapn+", "lgbtq"):
        return _sensivel(c, "lgbtqia", "LGBTQIA+")
    if tem(t, "identidade de genero", "genero", "sexo", "gender", "pronome", "pronomes", "pronouns"):
        if tem(t, "pronome", "pronomes", "pronouns"):
            return Resposta(c.p("pronomes"), regra="pronomes", sensivel=True)
        return _sensivel(c, "genero", "gênero")
    if tem(t, "data de nascimento", "idade", "quantos anos voce tem", "date of birth", "age", "estado civil",
           "filhos", "religiao", "gravida", "gestante"):
        # Perguntas que não deveriam ser feitas; só responde se você configurou.
        chave = "data_nascimento" if tem(t, "nascimento", "birth") else None
        return Resposta(c.p(chave) if chave else None, regra="pessoal_sensivel", sensivel=True,
                        nota="dado pessoal (idade/estado civil/família)")
    return None


# --- Dinheiro ---------------------------------------------------------------
def _regime_da_pergunta(c: Contexto) -> str:
    if tem(c.t, "pj", "pessoa juridica", "cnpj", "contractor", "freelancer"):
        return "PJ"
    if tem(c.t, "clt", "carteira assinada", "efetivo"):
        return "CLT"
    return c.p("regime_preferido", "CLT")


def r_salario(c: Contexto):
    t = c.t
    termos_salario = ("pretensao", "pretensao salarial", "expectativa salarial", "salario", "salarial",
                      "remuneracao", "faixa salarial", "salary", "compensation", "ctc", "valor hora",
                      "valor/hora", "quanto cobra", "quanto voce cobra", "hourly rate")
    if not tem(t, *termos_salario):
        return None
    atual = tem(t, "atual", "ultimo", "ultima", "anterior", "current", "present", "last", "recebe hoje")
    if tem(t, "beneficio", "beneficios", "benefits") and not tem(t, "pretensao", "salario"):
        return None

    if atual:
        mensal = c.p("salario_atual_mensal")
        regra = "salario_atual"
    else:
        regime = _regime_da_pergunta(c)
        if tem(t, "hora", "hour", "hourly", "valor hora", "valor/hora"):
            v = c.p("pretensao_pj_hora")
            return Resposta(_num(v), "numero", "pretensao_hora")
        mensal = c.p("pretensao_pj_mensal" if regime == "PJ" else "pretensao_clt_mensal")
        regra = f"pretensao_{regime.lower()}"

    if mensal is None:
        return Resposta(None, regra=regra, nota="valor salarial não configurado")
    mensal = float(mensal)
    if tem(t, "anual", "por ano", "ao ano", "annual", "yearly", "per year", "per annum", "a year"):
        mult = 12.0 if _regime_da_pergunta(c) == "PJ" else float(c.p("multiplicador_anual_clt", 13.33))
        return Resposta(_num(mensal * mult), "numero", regra + "_anual")
    return Resposta(_num(mensal), "numero", regra)


_REGIMES = {"pj": ("pj", "pessoa juridica"), "clt": ("clt", "carteira assinada", "efetivo", "efetiva"),
            "estagio": ("estagio", "estagiario", "estagiaria", "internship", "intern"),
            "cooperado": ("cooperado", "cooperada", "cooperativa"),
            "temporario": ("temporario", "temporaria", "temporary"),
            "freelancer": ("freelancer", "freela", "freelance", "autonomo", "autonoma")}


def _regime_citado(t: str) -> str | None:
    for chave, termos in _REGIMES.items():
        if tem(t, *termos):
            return chave
    return None


def r_regime(c: Contexto):
    t = c.t
    aceitos = [normalizar(x) for x in c.p("regimes_aceitos", ["CLT"])]
    if tem(t, "cnpj", "mei", "empresa aberta", "pessoa juridica aberta"):
        if c.sim_nao or tem(t, "possui", "tem", "voce tem", "voce possui"):
            return Resposta(_sn(c.p("possui_cnpj", False)), "sim_nao", "possui_cnpj")
    if tem(t, "regime", "modelo de contratacao", "tipo de contratacao", "forma de contratacao", "tipo de contrato",
           "vinculo", "employment type", "contract type"):
        if c.sim_nao:
            r = _regime_citado(t)
            return Resposta(_sn(r in aceitos), "sim_nao", "regime_aceito") if r else None
        return Resposta(c.p("regime_preferido", "CLT"), "texto", "regime_preferido")
    if c.sim_nao and tem(t, "aceita", "aceitaria", "trabalhar como", "contratacao", "contratado", "disponivel para"):
        r = _regime_citado(t)
        if r:
            return Resposta(_sn(r in aceitos), "sim_nao", "regime_aceito")
    return None


# --- Local e modelo de trabalho --------------------------------------------
_MODELOS = {"remoto": ("remoto", "home office", "remote", "100% remoto", "teletrabalho", "anywhere"),
            "hibrido": ("hibrido", "hybrid"),
            "presencial": ("presencial", "on-site", "onsite", "in office", "no escritorio", "in-person")}


def r_modelo_trabalho(c: Contexto):
    t = c.t
    aceitos = [normalizar(x) for x in c.p("modelos_aceitos", ["Remoto", "Híbrido", "Presencial"])]
    if tem(t, "modelo de trabalho", "regime de trabalho", "formato de trabalho", "modalidade", "work model",
           "work arrangement", "workplace type") and not c.sim_nao:
        return Resposta(c.p("modelo_preferido", "Remoto"), "texto", "modelo_preferido")
    if c.sim_nao:
        for chave, termos in _MODELOS.items():
            if tem(t, *termos):
                return Resposta(_sn(chave in aceitos), "sim_nao", f"aceita_{chave}")
        if tem(t, "comparecer", "ir ao escritorio", "deslocamento", "deslocar", "commute", "commuting"):
            ok = "presencial" in aceitos or "hibrido" in aceitos
            return Resposta(_sn(ok), "sim_nao", "aceita_deslocamento")
    return None


def r_mudanca_viagem(c: Contexto):
    t = c.t
    if tem(t, "mudanca", "mudar de cidade", "mudar-se", "se mudar", "realocacao", "realocar", "relocate",
           "relocation", "transferencia de cidade"):
        return Resposta(_sn(c.p("disponivel_mudanca", False)), "sim_nao", "mudanca")
    if tem(t, "viagem", "viagens", "viajar", "travel", "travelling", "traveling"):
        return Resposta(_sn(c.p("disponivel_viagens", False)), "sim_nao", "viagens")
    return None


def r_horario(c: Contexto):
    if not c.sim_nao:
        return None
    t = c.t
    disp = c.p("disponibilidade", {}) or {}
    mapa = [("fins_de_semana", ("fim de semana", "fins de semana", "sabado", "sabados", "domingo", "domingos", "weekend", "weekends")),
            ("noturno", ("noturno", "noite", "madrugada", "night shift", "overnight")),
            ("escala", ("escala", "12x36", "6x1", "5x2", "turnos", "revezamento", "shift", "shifts")),
            ("plantao", ("plantao", "plantoes", "sobreaviso", "on-call", "on call")),
            ("horario_comercial", ("horario comercial", "business hours"))]
    for chave, termos in mapa:
        if tem(t, *termos):
            v = disp.get(chave)
            if v is None and chave == "horario_comercial":
                v = True
            return Resposta(_sn(v), "sim_nao", f"disponibilidade_{chave}")
    return None


def r_inicio(c: Contexto):
    t = c.t
    if not tem(t, "aviso previo", "inicio", "iniciar", "comecar", "comecaria", "disponibilidade para inicio",
               "data de inicio", "prazo para", "start date", "notice period", "start working", "when can you start",
               "available to start", "imediato", "imediata", "imediatamente", "immediately"):
        return None
    if tem(t, "experiencia") and not tem(t, "aviso", "inicio", "comecar"):
        return None
    dias = c.p("aviso_previo_dias")
    if dias is None:
        return Resposta(None, regra="inicio", nota="aviso prévio não configurado")
    dias = int(dias)
    if c.sim_nao:
        if tem(t, "imediato", "imediata", "imediatamente", "immediately", "imediatamente?"):
            return Resposta(_sn(dias == 0), "sim_nao", "inicio_imediato")
        ns = numeros(t)
        if ns:
            return Resposta(_sn(dias <= ns[0]), "sim_nao", "inicio_em_ate")
        return None
    if c.opcoes:
        ops = op.uteis(c.opcoes)
        if dias == 0:
            for o in ops:
                if tem(o, "imediato", "imediata", "imediatamente", "immediately", "immediate"):
                    return Resposta(o, "texto", "inicio")
        melhor = None
        for o in ops:
            f = op_faixa(o)
            if f is None:
                continue
            lo, hi = f
            if tem(o, "semana", "semanas", "week", "weeks"):
                lo, hi = lo * 7, hi * 7
            elif tem(o, "mes", "meses", "month", "months"):
                lo, hi = lo * 30, hi * 30
            if dias <= hi and (melhor is None or hi < melhor[0]):
                melhor = (hi, o)
        return Resposta(melhor[1] if melhor else None, "texto", "inicio")
    if tem(t, "semana", "semanas", "weeks", "week"):
        return Resposta(str(dias // 7), "numero", "aviso_semanas")
    if tem(t, "mes", "meses", "month", "months"):
        return Resposta(str(dias // 30), "numero", "aviso_meses")
    if tem(t, "dias", "days", "quantos"):
        return Resposta(str(dias), "numero", "aviso_dias")
    return Resposta("Imediata" if dias == 0 else f"{dias} dias", "texto", "inicio")


def op_faixa(o):
    from .texto import faixa
    return faixa(o)


# --- Idiomas ----------------------------------------------------------------
_IDIOMAS = {"ingles": ("ingles", "english", "lingua inglesa"),
            "espanhol": ("espanhol", "spanish", "lingua espanhola", "castelhano"),
            "frances": ("frances", "french"), "alemao": ("alemao", "german"),
            "italiano": ("italiano", "italian"), "mandarim": ("mandarim", "chines", "mandarin", "chinese"),
            "japones": ("japones", "japanese")}


def r_idioma(c: Contexto):
    t = c.t
    for chave, termos in _IDIOMAS.items():
        if not tem(t, *termos):
            continue
        idiomas = {normalizar(k): v for k, v in (c.p("idiomas", {}) or {}).items()}
        meu = idiomas.get(chave)
        if meu is None:
            return Resposta(None, regra=f"idioma_{chave}", nota=f"nível de {chave} não configurado")
        meu_n = op.nivel(meu) or 0
        if c.sim_nao:
            pedido = op.nivel(t)
            if pedido is None:       # "Você fala inglês?"
                return Resposta(_sn(meu_n >= 2), "sim_nao", f"idioma_{chave}")
            return Resposta(_sn(meu_n >= pedido), "sim_nao", f"idioma_{chave}")
        return Resposta(meu, "nivel", f"idioma_{chave}")
    return None


# --- Formação ---------------------------------------------------------------
def r_formacao(c: Contexto):
    t = c.t
    esc = c.p("escolaridade")
    if tem(t, "escolaridade", "grau de instrucao", "nivel de formacao", "formacao academica", "nivel de ensino",
           "maior formacao", "education level", "highest level of education", "degree level"):
        if c.sim_nao:
            pass
        else:
            return Resposta(esc, "escolaridade", "escolaridade")
    if c.sim_nao and tem(t, "ensino superior", "graduacao", "superior completo", "faculdade", "bacharelado",
                         "pos-graduacao", "pos graduacao", "mba", "mestrado", "doutorado", "ensino medio",
                         "tecnico", "bachelor", "bachelor's", "degree", "master's", "masters", "phd"):
        if tem(t, "cursando", "estudando", "matriculado", "currently enrolled", "estuda"):
            return Resposta(_sn(c.p("cursando", False)), "sim_nao", "cursando")
        pedido = op.escolaridade(t)
        meu = op.escolaridade(esc) if esc else None
        if pedido is None or meu is None:
            return Resposta(None, regra="formacao_minima", nota="escolaridade não configurada")
        if tem(t, "tecnico") and not tem(t, "superior", "graduacao"):
            return Resposta(_sn(bool(c.p("curso_tecnico")) or meu >= 5), "sim_nao", "tecnico")
        return Resposta(_sn(meu >= pedido), "sim_nao", "formacao_minima")
    if c.sim_nao and tem(t, "estudante", "estuda atualmente", "cursando", "matriculado", "esta estudando"):
        return Resposta(_sn(c.p("cursando", False)), "sim_nao", "cursando")
    if not c.sim_nao:
        if tem(t, "semestre", "periodo") and tem(t, "curso", "faculdade", "graduacao", "esta", "cursando", "qual"):
            return Resposta(_num(c.p("semestre")), "numero", "semestre")
        if tem(t, "previsao de formatura", "previsao de conclusao", "conclusao do curso", "ano de formatura",
               "graduation date", "expected graduation"):
            return Resposta(c.p("previsao_conclusao"), "texto", "previsao_conclusao")
        if tem(t, "instituicao", "universidade", "faculdade", "university", "college", "school") and \
                not tem(t, "curso"):
            return Resposta(c.p("instituicao"), "texto", "instituicao")
        if tem(t, "curso", "area de formacao", "formacao", "field of study", "major"):
            return Resposta(c.p("curso"), "texto", "curso")
    return None


# --- CNH / veículo -----------------------------------------------------------
def r_cnh(c: Contexto):
    t = c.t
    if tem(t, "cnh", "carteira de habilitacao", "carteira de motorista", "habilitacao", "driver's license",
           "drivers license", "driving license"):
        if tem(t, "categoria", "category", "tipo") and not c.sim_nao:
            return Resposta(c.p("cnh_categoria"), "texto", "cnh_categoria")
        if c.sim_nao:
            cat = normalizar(c.p("cnh_categoria", ""))
            pedida = achar(t, "ab", "a", "b", "c", "d", "e")
            if pedida and tem(t, "categoria", "cnh " + pedida, "tipo " + pedida):
                return Resposta(_sn(bool(c.p("cnh", False)) and normalizar(pedida) in cat), "sim_nao", "cnh_categoria")
            return Resposta(_sn(c.p("cnh", False)), "sim_nao", "cnh")
        if c.opcoes:
            return Resposta(c.p("cnh_categoria") if c.p("cnh") else NAO, "texto", "cnh")
    if c.sim_nao and tem(t, "veiculo proprio", "carro proprio", "moto propria", "veiculo", "own car", "own vehicle"):
        return Resposta(_sn(c.p("veiculo_proprio", False)), "sim_nao", "veiculo_proprio")
    return None


# --- Experiência --------------------------------------------------------------
_QUALIF = ("com", "em", "no", "na", "nos", "nas", "using", "with", "in", "usando", "utilizando")


def _skill_na_pergunta(c: Contexto):
    skills = c.p("experiencia_por_skill", {}) or {}
    # nomes mais longos primeiro ("power bi" antes de "bi")
    for nome in sorted(skills, key=len, reverse=True):
        if tem(c.t, nome):
            return nome, skills[nome]
    return None, None


def r_experiencia(c: Contexto):
    t = c.t
    pergunta_anos = tem(t, "anos de experiencia", "tempo de experiencia", "anos voce tem", "quantos anos",
                        "years of experience", "years experience", "how many years", "experiencia profissional")
    pergunta_tem = c.sim_nao and tem(t, "experiencia", "conhecimento", "experience", "conhecimentos",
                                     "ja trabalhou com", "familiaridade", "dominio", "worked with")
    pergunta_nivel = (not c.sim_nao) and tem(t, "nivel de conhecimento", "nivel de experiencia", "nivel em",
                                             "proficiencia", "proficiency", "nivel de dominio")
    if not (pergunta_anos or pergunta_tem or pergunta_nivel):
        return None
    if tem(t, "lideranca", "gestao de pessoas", "liderou", "geriu", "managed", "people management") and \
            not _skill_na_pergunta(c)[0]:
        anos = c.p("anos_lideranca")
        if pergunta_tem:
            return Resposta(_sn(anos and float(anos) > 0) if anos is not None else None, "sim_nao", "lideranca")
        return Resposta(_num(anos), "numero", "anos_lideranca")

    nome, anos = _skill_na_pergunta(c)
    if pergunta_nivel:
        niveis = {normalizar(k): v for k, v in (c.p("nivel_por_skill", {}) or {}).items()}
        if nome and normalizar(nome) in niveis:
            return Resposta(niveis[normalizar(nome)], "nivel", f"nivel_{nome}")
        return None

    if nome is None:
        # Ferramenta/área que não está no perfil: usa a experiência total como resposta fixa
        # (escolha do usuário: "use a experiência como fixo").
        if tem(t, "com qual", "em qual", "quais ferramentas"):
            return None
        total = c.p("anos_experiencia_total")
        if total is None:
            return None
        if pergunta_tem:
            minimo = numeros(t)
            if minimo and tem(t, "anos", "ano", "years", "year"):
                return Resposta(_sn(float(total) >= minimo[0]), "sim_nao", "exp_total_fixa")
            return Resposta(_sn(float(total) > 0), "sim_nao", "exp_total_fixa")
        return Resposta(_num(total), "numero", "anos_experiencia_total")

    if pergunta_tem:
        minimo = numeros(t)
        if minimo and tem(t, "anos", "ano", "years", "year"):
            return Resposta(_sn(float(anos) >= minimo[0]), "sim_nao", f"exp_{nome}")
        return Resposta(_sn(float(anos) > 0), "sim_nao", f"exp_{nome}")
    return Resposta(_num(anos), "numero", f"exp_{nome}")


# --- Situação / histórico ------------------------------------------------------
def r_situacao(c: Contexto):
    t = c.t
    if c.sim_nao and tem(t, "trabalhando atualmente", "empregado atualmente", "esta empregado", "esta trabalhando",
                         "currently employed", "are you employed", "emprego atual"):
        return Resposta(_sn(c.p("empregado_atualmente", False)), "sim_nao", "empregado")
    if c.sim_nao and tem(t, "ja trabalhou", "ex-colaborador", "ex colaborador", "ja fez parte", "ja atuou na",
                         "previously worked", "worked for us", "worked here", "former employee"):
        if tem(t, "nesta empresa", "na empresa", "conosco", "aqui", "para nos", "no grupo", "do grupo", "empresas do grupo",
               "alguma das empresas", "nossa empresa", "for us", "here",
               "this company", "ex-colaborador", "ex colaborador", "former employee"):
            return Resposta(_sn(c.p("ja_trabalhou_na_empresa", False)), "sim_nao", "ex_colaborador")
    if c.sim_nao and tem(t, "parente", "parentes", "familiar", "familiares", "conjuge", "relative", "relatives"):
        return Resposta(_sn(c.p("parentes_na_empresa", False)), "sim_nao", "parentes")
    if c.sim_nao and tem(t, "primeiro emprego", "first job"):
        return Resposta(_sn(float(c.p("anos_experiencia_total", 0)) == 0), "sim_nao", "primeiro_emprego")
    if tem(t, "indicado", "indicacao", "indicou", "referral", "referred", "refered"):
        quem = c.p("indicado_por", "")
        if c.sim_nao:
            return Resposta(_sn(bool(quem)), "sim_nao", "indicacao")
        return Resposta(quem or NAO, "texto", "indicacao")
    if tem(t, "como soube", "como conheceu", "onde viu", "onde encontrou", "como chegou", "como ficou sabendo",
           "how did you hear", "how did you find", "where did you hear", "source"):
        return Resposta(c.p("como_soube_da_vaga", "LinkedIn"), "texto", "como_soube")
    if not c.sim_nao and tem(t, "empresa atual", "ultima empresa", "empregador atual", "ultimo empregador",
                             "current employer", "current company", "most recent employer"):
        return Resposta(c.p("empresa_atual"), "texto", "empresa_atual")
    if not c.sim_nao and tem(t, "cargo atual", "ultimo cargo", "funcao atual", "current title", "current position",
                             "current role", "job title"):
        return Resposta(c.p("cargo_atual"), "texto", "cargo_atual")
    return None


# --- Dados de contato -----------------------------------------------------------
def r_contato(c: Contexto):
    if c.sim_nao:
        if tem(c.t, "mora", "reside", "resides", "live in", "based in"):
            cidade, estado = c.p("cidade", ""), c.p("estado", "")
            if cidade and (tem(c.t, cidade) or (estado and tem(c.t, estado))):
                return Resposta(SIM, "sim_nao", "reside_local")
            return None   # local diferente: agente/você decidem (pode ser "região")
        return None
    t = c.t
    regras = [
        (("cpf",), "cpf"),
        (("rg", "documento de identidade"), "rg"),
        (("e-mail", "email", "endereco de email", "endereco eletronico"), "email"),
        (("whatsapp", "telefone", "celular", "contato telefonico", "phone", "mobile", "numero para contato"), "telefone"),
        (("linkedin",), "linkedin"),
        (("github", "git hub"), "github"),
        (("portfolio", "portifolio", "site pessoal", "website", "behance", "dribbble"), "portfolio"),
        (("cep", "codigo postal", "zip", "zip code", "postal code"), "cep"),
        (("bairro", "neighborhood"), "bairro"),
        (("estado", "uf", "state", "province"), "estado"),
        (("cidade", "municipio", "city", "cidade onde reside", "onde voce mora", "localizacao", "location"), "cidade"),
        (("endereco", "address", "logradouro"), "endereco"),
        (("pais", "country", "nacionalidade", "nationality"), "pais"),
    ]
    for termos, chave in regras:
        if tem(t, *termos):
            padrao = "Brasil" if chave == "pais" else None
            if chave == "pais" and tem(t, "nacionalidade", "nationality"):
                return Resposta(c.p("nacionalidade", "Brasileira"), "texto", "nacionalidade")
            return Resposta(c.p(chave, padrao), "texto", chave, chave in ("cpf", "rg"))
    if tem(t, "nome", "name", "sobrenome", "surname", "last name", "first name", "prenome"):
        nome = c.p("nome_completo", "")
        partes = nome.split()
        if tem(t, "sobrenome", "last name", "surname", "ultimo nome"):
            return Resposta(" ".join(partes[1:]) or None, "texto", "sobrenome")
        if tem(t, "primeiro nome", "first name", "prenome"):
            return Resposta(partes[0] if partes else None, "texto", "primeiro_nome")
        if tem(t, "nome social", "preferred name"):
            return Resposta(c.p("nome_social", partes[0] if partes else None), "texto", "nome_social")
        if tem(t, "nome completo", "full name", "seu nome", "your name", "nome") and \
                not tem(t, "empresa", "company", "instituicao", "curso", "referencia", "indicou", "gestor", "mae", "pai"):
            return Resposta(nome or None, "texto", "nome_completo")
    return None


# --- Textos longos ----------------------------------------------------------------
def r_textos(c: Contexto):
    t = c.t
    if tem(t, "carta de apresentacao", "cover letter", "carta"):
        return Resposta(c.p("carta_apresentacao"), "texto", "carta")
    if tem(t, "fale sobre voce", "fale um pouco sobre voce", "conte sobre voce", "conte-nos sobre voce",
           "apresente-se", "apresentacao pessoal", "resumo profissional", "sobre voce", "tell us about yourself",
           "summary", "resumo"):
        return Resposta(c.p("apresentacao"), "texto", "apresentacao")
    if tem(t, "titulo profissional", "headline"):
        return Resposta(c.p("titulo_profissional"), "texto", "titulo")
    if tem(t, "escala de 1 a 10", "de 0 a 10", "de 1 a 10", "scale of 1-10", "scale of 1 to 10"):
        return None   # depende do assunto: o agente lê o contexto
    return None


def r_consentimento(c: Contexto):
    '''Aceitar termos/política/LGPD: só com a sua resposta salva (nunca a IA).'''
    if tem(c.t, "politica de privacidade", "privacy policy", "termos de uso", "termo de consentimento", "lgpd",
           "13.709", "concorda com", "voce concorda", "do you agree", "you consent", "autoriza o uso", "autorizo"):
        return Resposta(None, "sim_nao", "consentimento", True, "aceite de termos/política: você decide")
    return None


REGRAS = [
    r_consentimento,
    r_autorizacao,      # antes de tudo: "trabalhar no Brasil" não é localização
    r_diversidade,
    r_salario,
    r_regime,
    r_inicio,
    r_idioma,
    r_cnh,
    r_formacao,
    r_experiencia,
    r_modelo_trabalho,
    r_mudanca_viagem,
    r_horario,
    r_situacao,
    r_textos,
    r_contato,
]


def aplicar(label: str, tipo_campo: str, opcoes, perfil: dict) -> Resposta | None:
    c = Contexto(label=label, t=normalizar(label), tipo_campo=tipo_campo, opcoes=list(opcoes or []), perfil=perfil)
    for regra in REGRAS:
        r = regra(c)
        if r is not None:
            return r
    return None
