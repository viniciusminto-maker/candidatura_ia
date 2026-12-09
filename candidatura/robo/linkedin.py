'''
Partes do LinkedIn que o robô usa: login, busca, página da vaga e botão de candidatura.

A busca é feita direto pela URL (cargo, local, raio, modelo de trabalho, data e
"candidatura simplificada"), sem clicar em filtros. Isso funciona com o LinkedIn
em português ou em inglês.
'''

import os
import re
import time
from dataclasses import dataclass, field
from urllib.parse import urlencode

from ..assistente.texto import normalizar, tem
from .navegador import achar, clicar, digitar, esperar, pausa, texto

BASE = os.environ.get("CANDIDATURA_LINKEDIN_URL", "https://www.linkedin.com").rstrip("/")

MODELO_WT = {"Presencial": "1", "Remoto": "2", "Híbrido": "3"}
PUBLICADAS = {"24h": "r86400", "semana": "r604800", "mes": "r2592000", "qualquer": None}


@dataclass
class Busca:
    cargo: str
    local: str
    raio_milhas: int | None      # None = sem raio (país inteiro)
    modelos: list                 # ["Presencial", "Híbrido"] ou ["Remoto"]
    so_a_cidade: str = ""         # nome da cidade quando raio = 0 (pula outras cidades)

    @property
    def descricao(self) -> str:
        onde = self.local + (f" (+{self.raio_milhas} mi)" if self.raio_milhas else "")
        return f'"{self.cargo}" · {"/".join(self.modelos)} · {onde}'


def montar_buscas(cfg: dict) -> list[Busca]:
    '''Presencial/Híbrido na cidade (e região); Remoto no país inteiro.'''
    from ..config import RAIOS_KM
    buscas = []
    modelos = cfg.get("modelos_busca") or []
    locais = [m for m in modelos if m in ("Presencial", "Híbrido")]
    raio_km = int(cfg.get("raio_km") or 0)
    cidade = (cfg.get("cidade_busca") or "").strip()
    for cargo in cfg.get("cargos_buscados") or []:
        if locais and cidade:
            buscas.append(Busca(cargo, cidade, RAIOS_KM.get(raio_km, 25) or None, locais,
                                so_a_cidade=cidade.split(",")[0].strip() if raio_km == 0 else ""))
        if "Remoto" in modelos:
            buscas.append(Busca(cargo, cfg.get("pais_remoto") or "Brasil", None, ["Remoto"]))
    return buscas


def url_busca(b: Busca, publicadas: str, pagina: int) -> str:
    # A busca nova do LinkedIn às vezes ignora o filtro de local: põe a cidade no texto também
    palavras = f"{b.cargo} em {b.so_a_cidade}" if b.so_a_cidade else b.cargo
    params = {"keywords": palavras, "location": b.local, "f_AL": "true", "sortBy": "DD",
              "f_WT": ",".join(MODELO_WT[m] for m in b.modelos if m in MODELO_WT)}
    if b.raio_milhas:
        params["distance"] = str(b.raio_milhas)
    tpr = PUBLICADAS.get(publicadas)
    if tpr:
        params["f_TPR"] = tpr
    if pagina:
        params["start"] = str(25 * pagina)
    return f"{BASE}/jobs/search/?{urlencode(params)}"


# ------------------------------------------------------------------ login
def esta_logado(drv) -> bool:
    '''Logado = está numa página interna do LinkedIn e não há formulário de login na tela.'''
    url = drv.current_url or ""
    if any(x in url for x in ("/login", "/checkpoint", "/authwall", "/uas/", "signup", "/signin")):
        return False
    if achar(drv, css="#username, #password, input[name='session_key'], input[name='session_password']"):
        return False
    caminho = url.split("linkedin.com", 1)[-1] if "linkedin.com" in url else url.split("//", 1)[-1].split("/", 1)[-1]
    interno = any(x in "/" + caminho.lstrip("/") for x in ("/feed", "/jobs", "/in/", "/mynetwork", "/messaging", "/notifications"))
    menu = achar(drv, css="nav.global-nav, header.global-nav, #global-nav, [data-test-global-nav], "
                          "a[href*='/mynetwork/'], a[href*='/messaging/'], a[href*='/notifications/']")
    return interno or bool(menu)


def salvar_pagina(drv, pasta: str, nome: str):
    '''Guarda o HTML da página (ajuda a corrigir quando o LinkedIn muda).'''
    try:
        os.makedirs(pasta, exist_ok=True)
        with open(os.path.join(pasta, f"{nome}.html"), "w", encoding="utf-8") as f:
            f.write(drv.page_source or "")
    except Exception:
        pass


def entrar(drv, email: str, senha: str, log, deve_parar=lambda: False) -> bool:
    drv.get(f"{BASE}/feed/")
    pausa(1.5, 3)
    if esta_logado(drv):
        log("Já estava logado no LinkedIn.")
        return True
    log("Fazendo login no LinkedIn...")
    drv.get(f"{BASE}/login")
    css_email = ("#username, input[name='session_key'], input[type='email'], input[autocomplete='username'], "
                 "input[autocomplete='webauthn'], input[id*='username'], input[name*='email']")
    campo = esperar(drv, css=css_email, segundos=15)
    if campo is None:
        # Tela "Bem-vindo de volta": escolher outra conta / usar e-mail
        outra = esperar(drv, xpath="//button[contains(., 'outra conta') or contains(., 'another account') "
                                   "or contains(., 'Entrar com e-mail') or contains(., 'Sign in with email')]", segundos=3)
        if outra:
            clicar(outra)
        campo = esperar(drv, css=css_email, segundos=8)
    if campo:
        clicar(campo)
        digitar(campo, email)
        senha_el = esperar(drv, css="#password, input[name='session_password'], input[type='password']", segundos=5)
        if senha_el:
            clicar(senha_el)
            digitar(senha_el, senha)
        # Só o botão "Entrar" do formulário (nunca "Entrar com Google/Microsoft/Apple")
        botao = esperar(drv, xpath="//form//button[@type='submit'] | //button[normalize-space(.)='Entrar' or "
                                   "normalize-space(.)='Sign in']", segundos=5)
        if botao:
            clicar(botao)
    else:
        log("Não achei o campo de e-mail na página de login do LinkedIn.")
    # Verificação de segurança (código por e-mail, "não sou robô"): você resolve na janela do Chrome.
    fim = time.time() + 300
    avisou = False
    while time.time() < fim:
        time.sleep(2)
        if deve_parar():
            return False
        if esta_logado(drv):
            log("Login feito.")
            return True
        if "/checkpoint" in (drv.current_url or "") and not avisou:
            log("O LinkedIn pediu uma verificação. Resolva na janela do Chrome deste robô (você tem 5 minutos).")
            avisou = True
    log("Não consegui entrar no LinkedIn. Confira o e-mail e a senha em \"Meu perfil\".")
    return False


# ------------------------------------------------------------------ busca
_CARD_IDS = ("[data-occludable-job-id]", "[data-job-id]", "[componentkey^='job-card-component-ref-']",
             "a[href*='/jobs/view/']")


def listar_vagas(drv, url: str) -> list[str]:
    '''IDs das vagas da página de resultados (rola a lista para carregar todas).'''
    drv.get(url)
    limpar_tela(drv)
    if not esperar(drv, css=", ".join(_CARD_IDS) + ", .jobs-search-no-results-banner, .jobs-search-two-pane__no-results-banner",
                   segundos=15):
        return []
    time.sleep(2)
    coletar = '''
        const ids = window.__cbrIds || (window.__cbrIds = []);
        const txt = window.__cbrTxt || (window.__cbrTxt = {});
        const add = (v, el) => { if (v && /^\\d+$/.test(v)) { if (!ids.includes(v)) ids.push(v);
          if (el && !txt[v]) txt[v] = (el.innerText || "").slice(0, 400); } };
        document.querySelectorAll("[data-occludable-job-id],[data-job-id]").forEach(e =>
          add(e.getAttribute("data-occludable-job-id") || e.getAttribute("data-job-id"), e));
        document.querySelectorAll("[componentkey^='job-card-component-ref-']").forEach(e =>
          add(e.getAttribute("componentkey").replace("job-card-component-ref-", ""), e));
        document.querySelectorAll("a[href*='/jobs/view/']").forEach(a => {
          const m = (a.getAttribute("href") || "").match(/\\/jobs\\/view\\/(\\d+)/); if (m) add(m[1]); });
        // rola a lista (o LinkedIn só desenha os cartões visíveis)
        const card = document.querySelector("[componentkey^='job-card-component-ref-'],[data-occludable-job-id],a[href*='/jobs/view/']");
        let el = card;
        while (el && el !== document.body) {
          const st = getComputedStyle(el);
          if ((st.overflowY === "auto" || st.overflowY === "scroll") && el.scrollHeight > el.clientHeight) break;
          el = el.parentElement;
        }
        if (el && el !== document.body) el.scrollTop += el.clientHeight * 0.8; else window.scrollBy(0, window.innerHeight * 0.8);
        return ids.length;'''
    try:
        drv.execute_script("window.__cbrIds = []; window.__cbrTxt = {};")
        anterior, parado = -1, 0
        for _ in range(20):
            n = drv.execute_script(coletar)
            parado = parado + 1 if n == anterior else 0
            if parado >= 3:
                break
            anterior = n
            time.sleep(0.7)
        ids = drv.execute_script("return window.__cbrIds || [];") or []
        CARTOES.clear()
        CARTOES.update(drv.execute_script("return window.__cbrTxt || {};") or {})
        return ids
    except Exception:
        return []


CARTOES: dict = {}   # id da vaga -> texto do cartão na busca (título, empresa, cidade)


# ------------------------------------------------------------- limpeza
_FECHAR = ("fechar", "dismiss", "close", "agora nao", "not now", "nao, obrigado", "no thanks", "pular", "skip",
           "mais tarde", "later", "entendi", "got it", "ok")


def limpar_tela(drv, log=None) -> int:
    '''Fecha anúncios, ofertas do Premium, pop-ups e abas extras e volta para as vagas.
    Nunca mexe na janela do formulário de candidatura.'''
    fechados = 0
    # Abas/janelas extras abertas por anúncios
    try:
        abas = drv.window_handles
        if len(abas) > 1:
            principal = abas[0]
            for a in abas[1:]:
                drv.switch_to.window(a)
                drv.close()
                fechados += 1
            drv.switch_to.window(principal)
    except Exception:
        pass
    # Saiu do LinkedIn (clicou num anúncio): volta
    try:
        if "linkedin.com" not in (drv.current_url or "") and BASE.startswith("https://www.linkedin.com"):
            drv.get(f"{BASE}/jobs/")
            fechados += 1
    except Exception:
        pass
    # Janelas por cima da página que não são a candidatura
    for _ in range(3):
        achou = False
        for d in achar(drv, css="dialog[open], [role='dialog'], [role='alertdialog'], .artdeco-modal, .msg-overlay-conversation-bubble"):
            t = texto(d)
            if tem(t, "candidate-se", "candidatar-se", "apply to", "informacoes de contato", "perguntas adicionais",
                   "descartar candidatura", "discard application", "salvar esta candidatura", "save this application"):
                continue   # é o formulário (ou a pergunta de descartar): não mexe
            for b in d.find_elements("css selector", "button"):
                rot = (b.get_attribute("aria-label") or "") + " " + texto(b)
                if tem(rot, *_FECHAR) and b.is_displayed():
                    clicar(b)
                    fechados += 1
                    achou = True
                    time.sleep(0.5)
                    break
        if not achou:
            break
    if fechados and log:
        log(f"  🧹 fechei {fechados} anúncio(s)/janela(s) que não eram da vaga")
    return fechados


# ------------------------------------------------------------------ vaga
@dataclass
class Vaga:
    id: str
    titulo: str = ""
    empresa: str = ""
    local: str = ""
    descricao: str = ""
    simplificada: bool = False
    ja_candidatou: bool = False
    link: str = ""
    extras: dict = field(default_factory=dict)


_BOTAO_CANDIDATAR = ("button#jobs-apply-button-id, button.jobs-apply-button, "
                     "button[data-live-test-job-apply-button], .jobs-apply-button--top-card button, "
                     "button[aria-label*='andidatura simplificada'], button[aria-label*='Easy Apply'], "
                     "button[aria-label*='Candidatar-se'], a[aria-label*='Candidatar-se']")


def abrir_vaga(drv, job_id: str) -> Vaga:
    v = Vaga(id=job_id, link=f"{BASE}/jobs/view/{job_id}/")
    drv.get(v.link)
    esperar(drv, css="h1, main, button[aria-label*='andidatura'], button[aria-label*='Apply']", segundos=15)
    pausa(0.8, 1.5)
    limpar_tela(drv)
    v.titulo = texto(esperar(drv, css="h1", segundos=1))
    partes_titulo = [x.strip() for x in (drv.title or "").split("|")]
    if not v.titulo and partes_titulo and partes_titulo[0] and partes_titulo[0] != "LinkedIn":
        v.titulo = partes_titulo[0]
    topo = esperar(drv, css=".job-details-jobs-unified-top-card__container--two-pane, .jobs-unified-top-card, "
                            ".job-details-jobs-unified-top-card__primary-description-container, main", segundos=3)
    texto_topo = texto(topo)
    emp = achar(drv, css=".job-details-jobs-unified-top-card__company-name a, .jobs-unified-top-card__company-name a, "
                         "a[href*='/company/']")
    v.empresa = next((texto(e).split("\n")[0] for e in emp if texto(e)), "")
    if not v.empresa and len(partes_titulo) >= 3:
        v.empresa = partes_titulo[1]
    linha_local = achar(drv, css=".job-details-jobs-unified-top-card__primary-description-container, "
                                 ".job-details-jobs-unified-top-card__tertiary-description-container, "
                                 ".jobs-unified-top-card__bullet")
    v.local = (texto(linha_local[0]) if linha_local else "").split("·")[0].strip()[:120]
    if not v.local:
        # Visual novo: "Empresa / Título / Cidade, UF · há 2 dias · ..." no começo da página
        linhas = [l.strip() for l in texto_topo.splitlines() if l.strip()]
        for l in linhas[:8]:
            if "·" in l:
                v.local = l.split("·")[0].strip()[:120]
                break
    desc = esperar(drv, css="#job-details, .jobs-description__content, .jobs-box__html-content, .jobs-description",
                   segundos=3)
    v.descricao = (texto(desc) or texto_topo)[:6000]
    botoes = achar(drv, css=_BOTAO_CANDIDATAR)
    rotulo = " ".join((b.get_attribute("aria-label") or "") + " " + texto(b) for b in botoes)
    v.simplificada = tem(rotulo, "candidatura simplificada", "easy apply")
    v.ja_candidatou = tem(texto_topo + " " + texto(esperar(drv, css=".artdeco-inline-feedback--success, "
                                                                     ".jobs-s-apply__application-link", segundos=1)),
                          "candidatou-se", "candidatura enviada", "applied", "voce se candidatou", "you applied")
    v.extras["texto_topo"] = texto_topo[:500]
    return v


def na_cidade(v: Vaga, cidade: str) -> bool:
    if not cidade:
        return True
    return tem(v.local or v.extras.get("texto_topo", ""), cidade)


def abrir_candidatura(drv):
    '''Clica em "Candidatura simplificada" e devolve a janela (modal) do formulário.'''
    limpar_tela(drv)
    botoes = achar(drv, css=_BOTAO_CANDIDATAR)
    if not botoes or not clicar(botoes[0]):
        return None
    # Pode haver outras janelas na página (mensagens, menus): pega a do formulário de candidatura
    css = ("dialog[open], [data-testid='dialog'], .jobs-easy-apply-modal, "
           "div[data-test-modal][role='dialog'], div[role='dialog']")
    fim = time.time() + 12
    while time.time() < fim:
        for d in achar(drv, css=css):
            t = texto(d)
            if tem(t, "candidate-se", "candidatar-se", "apply to", "informacoes de contato", "contact info",
                   "curriculo", "resume", "perguntas adicionais") or \
                    d.find_elements("css selector", "input, select, textarea"):
                return d
        time.sleep(0.5)
    return None


def conta_restringida(drv) -> bool:
    '''LinkedIn limitou candidaturas (limite diário/suspeita).'''
    t = normalizar(texto(esperar(drv, css="div[role='alertdialog'], .artdeco-toast-item, div[role='dialog'], dialog[open]", segundos=1)))
    return bool(re.search(r"limite|limit|excedeu|reached the|try again tomorrow|tente novamente amanha", t))
