'''
Preenche e envia o formulário da candidatura simplificada, página por página.

Em cada página:
  1. acha os campos (texto, número, lista, opções, caixas, texto longo, arquivo);
  2. pula o que o LinkedIn já preencheu;
  3. pergunta ao Assistente (resposta salva -> regras -> agente Ollama -> pendente);
  4. anexa o currículo onde houver campo de currículo;
  5. clica em Avançar / Revisar / Enviar candidatura.

Caixas de consentimento/termos só são marcadas se VOCÊ tiver dito "Sim" para
aquela pergunta na tela "Respostas salvas".
'''

import hashlib
import os
import time

from selenium.common.exceptions import StaleElementReferenceException, WebDriverException
from selenium.webdriver.common.by import By

from ..assistente.anexos import classificar, ja_enviado
from ..assistente.opcoes import uteis
from ..assistente.texto import normalizar, tem, eh_sim
from .navegador import achar, clicar, digitar, esperar, pausa, texto

_PLACEHOLDERS = ("selecione uma opcao", "select an option", "selecione", "escolha", "choose")
_CONSENTIMENTO = ("concordo", "aceito", "termos", "politica de privacidade", "lgpd", "consentimento", "autorizo",
                  "i agree", "i accept", "terms", "privacy policy", "consent", "acknowledge", "declaro", "certifico")


def _eh_arquivo(nome) -> bool:
    return bool(nome) and normalizar(nome).rstrip(".").endswith((".pdf", ".doc", ".docx"))


def _sem_repeticao(t: str) -> str:
    '''O LinkedIn repete o texto (versão visível + versão para leitor de tela): "AbcAbc" -> "Abc".'''
    t = t.strip()
    meio = len(t) // 2
    if len(t) % 2 == 0 and meio and t[:meio] == t[meio:]:
        return t[:meio].strip()
    return t


def _rotulo_limpo(t: str) -> str:
    linhas = [_sem_repeticao(l.strip(" *")) for l in (t or "").splitlines() if l.strip(" *")]
    linhas = [l for l in linhas if normalizar(l) not in ("obrigatorio", "required", "*", "opcional", "optional")]
    return linhas[0] if linhas else ""


class Formulario:
    MAX_PAGINAS = 15

    def __init__(self, drv, modal, assistente, descricao_vaga: str, curriculo: str = "",
                 carta: str = "", log=print):
        self.drv = drv
        self.modal = modal
        self.a = assistente
        self.descricao = descricao_vaga
        self.curriculo = curriculo
        self.carta = carta
        self.log = log
        self.sem_resposta: list[str] = []
        self.curriculo_anexado = ""

    # ------------------------------------------------------------- rótulos
    def _rotulo(self, el) -> str:
        try:
            ident = el.get_attribute("id")
            if ident:
                for lb in self.modal.find_elements(By.CSS_SELECTOR, f"label[for='{ident}']"):
                    r = _rotulo_limpo(texto(lb))
                    if r:
                        return r
            r = _rotulo_limpo(el.get_attribute("aria-label") or "")
            if r:
                return r
            # Sobe até achar um bloco com texto
            pai = el
            for _ in range(4):
                pai = pai.find_element(By.XPATH, "..")
                r = _rotulo_limpo(texto(pai))
                if r and normalizar(r) not in _PLACEHOLDERS:
                    return r
        except WebDriverException:
            pass
        return ""

    # -------------------------------------------------------------- campos
    def _responder(self, rotulo, tipo, opcoes=None):
        if not rotulo:
            return None
        r = self.a.responder(rotulo, tipo, opcoes, self.descricao)
        if r in (None, ""):
            self.sem_resposta.append(rotulo)
            self.log(f'   ? sem resposta: "{rotulo}"')
        else:
            self.log(f'   ✔ "{rotulo}" → {r if len(str(r)) < 60 else str(r)[:57] + "..."}')
        return r

    def _opcoes_radio(self, grupo):
        itens = []
        for inp in grupo.find_elements(By.CSS_SELECTOR, "input[type='radio']"):
            ident = inp.get_attribute("id")
            lb = grupo.find_elements(By.CSS_SELECTOR, f"label[for='{ident}']") if ident else []
            nome = _rotulo_limpo(texto(lb[0])) if lb else ""
            if not nome:
                # Visual novo: o texto da opção fica ao lado do botão, não no <label>
                try:
                    nome = _rotulo_limpo(texto(inp.find_element(By.XPATH, "../..")))
                except WebDriverException:
                    nome = ""
            if not nome or normalizar(nome) == "on":
                nome = inp.get_attribute("value") or ""
            itens.append((nome, inp, lb[0] if lb and lb[0].is_displayed() else inp))
        return itens

    def _radios(self):
        for grupo in achar(self.modal, css="fieldset, [role='radiogroup']"):
            radios = grupo.find_elements(By.CSS_SELECTOR, "input[type='radio']")
            if radios and _eh_arquivo(radios[0].get_attribute("aria-label")):
                continue   # lista de currículos: tratada em _arquivos
            itens = self._opcoes_radio(grupo)
            if not itens or any(i[1].is_selected() for i in itens):
                continue
            leg = achar(grupo, css="legend")
            rotulo = (_rotulo_limpo(texto(leg[0])) if leg else "") or \
                _rotulo_limpo(radios[0].get_attribute("aria-label") or "") or _rotulo_limpo(texto(grupo))
            r = self._responder(rotulo, "radio", [i[0] for i in itens])
            for nome, _, alvo in itens:
                if r is not None and normalizar(nome) == normalizar(r):
                    clicar(alvo)
                    break

    def _caixas(self):
        for grupo in achar(self.modal, css="fieldset"):
            caixas = grupo.find_elements(By.CSS_SELECTOR, "input[type='checkbox']")
            if not caixas or any(c.is_selected() for c in caixas):
                continue
            leg = achar(grupo, css="legend")
            rotulo = _rotulo_limpo(texto(leg[0])) if leg else _rotulo_limpo(texto(grupo))
            nomes = []
            for c in caixas:
                lb = grupo.find_elements(By.CSS_SELECTOR, f"label[for='{c.get_attribute('id')}']")
                nomes.append((_rotulo_limpo(texto(lb[0])) if lb else "", c, lb[0] if lb else c))
            if len(caixas) == 1 or tem(rotulo + " " + nomes[0][0], *_CONSENTIMENTO):
                # Consentimento: só com a sua autorização salva
                salvo = self.a.memoria.buscar(rotulo or nomes[0][0])
                if salvo and eh_sim(salvo.get("resposta")):
                    clicar(nomes[0][2])
                    self.log(f'   ✔ caixa marcada (você autorizou): "{rotulo or nomes[0][0]}"')
                else:
                    self.a.memoria.registrar_pendente(rotulo or nomes[0][0], "radio", ["Sim", "Não"],
                                                      "Caixa de consentimento/termos: responda Sim para o robô marcar.")
                    self.sem_resposta.append(rotulo or nomes[0][0])
                    self.log(f'   ? consentimento aguardando você: "{rotulo or nomes[0][0]}"')
                continue
            r = self._responder(rotulo, "select", [n[0] for n in nomes])
            for nome, _, alvo in nomes:
                if r and normalizar(nome) == normalizar(r):
                    clicar(alvo)

    def _listas(self):
        for el in achar(self.modal, css="select"):
            try:
                ops = el.find_elements(By.TAG_NAME, "option")
                nomes = [(o.get_attribute("textContent") or "").strip() for o in ops]
                idx = int(self.drv.execute_script("return arguments[0].selectedIndex;", el) or 0)
            except (WebDriverException, ValueError, TypeError):
                continue
            atual = normalizar(nomes[idx]) if 0 <= idx < len(nomes) else ""
            if atual and not any(atual.startswith(p) for p in _PLACEHOLDERS):
                continue
            r = self._responder(self._rotulo(el), "select", uteis(nomes))
            if not r:
                continue
            for i, nome in enumerate(nomes):
                if normalizar(nome) == normalizar(r):
                    try:
                        ops[i].click()
                    except WebDriverException:
                        pass
                    # garante (e avisa o site) mesmo se o clique não pegou
                    self.drv.execute_script(
                        "const s=arguments[0]; if (s.selectedIndex!==arguments[1]) { s.selectedIndex=arguments[1]; }"
                        "s.dispatchEvent(new Event('input',{bubbles:true})); s.dispatchEvent(new Event('change',{bubbles:true}));",
                        el, i)
                    break

    def _textos(self):
        css = ("input[type='text'], input[type='number'], input[type='tel'], input[type='email'], "
               "input[type='url'], input:not([type])")
        for el in achar(self.modal, css=css):
            try:
                if el.get_attribute("disabled") or el.get_attribute("readonly") or (el.get_attribute("value") or "").strip():
                    continue
            except StaleElementReferenceException:
                continue
            rotulo = self._rotulo(el)
            r = self._responder(rotulo, "texto")
            if r in (None, ""):
                continue
            if (el.get_attribute("type") or "") == "number":
                r = "".join(ch for ch in str(r) if ch.isdigit() or ch in ".,").replace(",", ".") or r
            digitar(el, r)
            if el.get_attribute("role") == "combobox" or el.get_attribute("aria-autocomplete"):
                # Campo com sugestões (ex.: cidade): escolhe a primeira
                time.sleep(1.5)
                sug = esperar(self.drv, css="[role='listbox'] [role='option'], .basic-typeahead__selectable", segundos=3)
                if sug:
                    clicar(sug)

    def _textos_longos(self):
        for el in achar(self.modal, css="textarea"):
            if (el.get_attribute("value") or "").strip():
                continue
            r = self._responder(self._rotulo(el), "textarea")
            if r:
                digitar(el, r)

    def _curriculo_lista(self) -> bool:
        '''Visual novo: currículos numa lista + botão "Carregar currículo". Escolhe (ou envia) o seu.'''
        radios = [r for r in self.modal.find_elements(By.CSS_SELECTOR, "input[type='radio']")
                  if _eh_arquivo(r.get_attribute("aria-label"))]
        botao = [b for b in achar(self.modal, css="button")
                 if tem(texto(b), "carregar curriculo", "upload resume", "carregar")]
        if not radios and not botao:
            return False
        if not self.curriculo or not os.path.exists(self.curriculo):
            return True   # sem arquivo: fica o que o LinkedIn já escolheu
        nome = os.path.basename(self.curriculo)
        meu = [r for r in radios if normalizar(r.get_attribute("aria-label") or "") == normalizar(nome)]
        if not meu and botao:
            # Pega o <input type=file> que o site cria ao clicar, sem abrir a janela do Windows
            self.drv.execute_script("""
              if (!HTMLInputElement.prototype.__cbrClick) {
                HTMLInputElement.prototype.__cbrClick = HTMLInputElement.prototype.click;
                HTMLInputElement.prototype.click = function () {
                  if (this.type === 'file') {
                    this.setAttribute('data-cbr-upload', '1');
                    if (!this.isConnected) document.body.appendChild(this);
                    return;
                  }
                  return HTMLInputElement.prototype.__cbrClick.call(this);
                };
              }
              document.querySelectorAll('input[data-cbr-upload]').forEach(e => e.removeAttribute('data-cbr-upload'));""")
            clicar(botao[0])
            time.sleep(1)
            inp = self.drv.find_elements(By.CSS_SELECTOR, "input[data-cbr-upload]")
            if inp:
                self.drv.execute_script(
                    "arguments[0].style.cssText='display:block;position:fixed;left:0;top:0;width:2px;height:2px;opacity:0.01';",
                    inp[-1])
                try:
                    inp[-1].send_keys(os.path.abspath(self.curriculo))
                    self.log(f"   📎 currículo enviado: {nome}")
                except WebDriverException as e:
                    self.log(f"   não consegui enviar o currículo: {type(e).__name__}")
                time.sleep(4)
            radios = [r for r in self.modal.find_elements(By.CSS_SELECTOR, "input[type='radio']")
                      if _eh_arquivo(r.get_attribute("aria-label"))]
            meu = [r for r in radios if normalizar(r.get_attribute("aria-label") or "") == normalizar(nome)]
        if meu:
            if not meu[0].is_selected():
                clicar(meu[0])
            self.curriculo_anexado = nome
        return True

    def _arquivos(self):
        if self._curriculo_lista():
            return
        campos = self.modal.find_elements(By.CSS_SELECTOR, "input[type='file']")
        if not campos:
            return
        tela = texto(self.modal)
        for campo in campos:
            contexto = " ".join([campo.get_attribute("aria-label") or "", campo.get_attribute("name") or "",
                                 campo.get_attribute("id") or "", self._rotulo(campo)])
            tipo = classificar(contexto)
            arquivo = {"curriculo": self.curriculo, "carta": self.carta}.get(tipo)
            if not arquivo or not os.path.exists(arquivo):
                continue
            if tipo == "curriculo" and ja_enviado(arquivo, tela):
                self.curriculo_anexado = os.path.basename(arquivo)
                self._escolher_curriculo(os.path.basename(arquivo))
                continue
            try:
                campo.send_keys(os.path.abspath(arquivo))
                time.sleep(2)
                self.log(f"   📎 anexado ({tipo}): {os.path.basename(arquivo)}")
                if tipo == "curriculo":
                    self.curriculo_anexado = os.path.basename(arquivo)
            except WebDriverException as e:
                self.log(f"   não consegui anexar {os.path.basename(arquivo)}: {type(e).__name__}")

    def _escolher_curriculo(self, nome):
        '''O currículo já está no LinkedIn: garante que é ele o selecionado.'''
        for card in achar(self.modal, xpath=f".//*[contains(normalize-space(.), '{nome}')]/ancestor::div[.//button or .//input][1]"):
            botoes = card.find_elements(By.XPATH, ".//button[contains(@aria-label,'Selecionar') or contains(@aria-label,'Select') "
                                                  "or contains(.,'Selecionar') or contains(.,'Select')]")
            for b in botoes:
                if (b.get_attribute("aria-pressed") or "") != "true" and (b.get_attribute("aria-checked") or "") != "true":
                    clicar(b)
            return

    def _nao_seguir_empresa(self):
        for c in self.modal.find_elements(By.CSS_SELECTOR, "input[type='checkbox']"):
            ident = c.get_attribute("id") or ""
            lb = self.modal.find_elements(By.CSS_SELECTOR, f"label[for='{ident}']") if ident else []
            if (("follow" in ident.lower()) or (lb and tem(texto(lb[0]), "seguir", "follow"))) and c.is_selected():
                clicar(lb[0] if lb else c)

    _JS_ROLAR = """
      const raiz = arguments[0], ate = arguments[1];
      const alvos = [raiz, ...raiz.querySelectorAll('*')].filter(e => {
        const st = getComputedStyle(e);
        return (st.overflowY === 'auto' || st.overflowY === 'scroll') && e.scrollHeight > e.clientHeight + 5;
      });
      alvos.forEach(e => { e.scrollTop = ate === 'fim' ? e.scrollHeight : (ate === 'inicio' ? 0 : e.scrollTop + e.clientHeight * 0.7); });
      return alvos.length ? Math.max(...alvos.map(e => e.scrollHeight - e.clientHeight - e.scrollTop)) : 0;"""

    def _rolar(self, ate="passo"):
        try:
            return self.drv.execute_script(self._JS_ROLAR, self.modal, ate) or 0
        except WebDriverException:
            return 0

    def _rolar_formulario(self):
        '''Formulário grande: rola até o fim (para o LinkedIn desenhar todos os campos) e volta ao topo.'''
        for _ in range(15):
            if self._rolar("passo") <= 2:
                break
            time.sleep(0.3)
        self._rolar("inicio")
        time.sleep(0.2)

    def preencher_pagina(self):
        self._rolar_formulario()
        self._arquivos()
        self._radios()
        self._listas()
        self._textos()
        self._textos_longos()
        self._caixas()

    # ------------------------------------------------------------- botões
    def _botao(self):
        botoes = achar(self.modal, css="footer button, .jobs-easy-apply-modal__footer button, button.artdeco-button--primary")
        botoes = botoes or achar(self.modal, css="button")
        botoes = [b for b in botoes if not tem((b.get_attribute("aria-label") or "") + " " + texto(b),
                                                "voltar", "back", "fechar", "dismiss", "carregar", "upload")]
        for chave, termos in (("enviar", ("enviar candidatura", "submit application", "enviar")),
                              ("revisar", ("revisar", "review", "revise sua candidatura", "review your application", "avaliar")),
                              ("avancar", ("avancar", "next", "continuar", "continue", "proxima", "continue to next step"))):
            for b in botoes:
                rot = (b.get_attribute("aria-label") or "") + " " + texto(b)
                if tem(rot, *termos) and b.is_enabled():
                    return chave, b
        return None, None

    def _erros(self) -> list[str]:
        return [texto(e) for e in achar(self.modal, css=".artdeco-inline-feedback--error, [data-test-form-element-error-messages], "
                                                         "[id^='error-message'], [role='alert']")
                if texto(e)]

    def _assinatura(self) -> str:
        return hashlib.md5(normalizar(texto(self.modal))[:3000].encode()).hexdigest()

    def executar(self, teste: bool = False) -> tuple[str, str]:
        '''Retorna (status, detalhe): "enviada", "teste", "travou" ou "erro".'''
        repetidas, anterior = 0, None
        for _ in range(self.MAX_PAGINAS):
            try:
                self.preencher_pagina()
            except StaleElementReferenceException:
                pausa(0.5, 1)
                continue
            acao, botao = self._botao()
            if acao is None:
                # O LinkedIn abre a janela vazia e só depois carrega o formulário: espera aparecer
                for _ in range(20):
                    time.sleep(1)
                    acao, botao = self._botao()
                    if acao:
                        break
                if acao is None:
                    return "erro", "não achei o botão de avançar"
                try:
                    self.preencher_pagina()
                except StaleElementReferenceException:
                    pass
                acao, botao = self._botao()
                if acao is None:
                    return "erro", "não achei o botão de avançar"
            self._rolar("fim")   # o botão fica no fim do formulário
            acao, botao = self._botao() if self._botao()[0] else (acao, botao)
            if acao == "enviar":
                self._nao_seguir_empresa()
                if teste:
                    return "teste", "modo teste: tudo preenchido, não enviada"
                clicar(botao)
                time.sleep(3)
                self._fechar_confirmacao()
                return "enviada", ""
            assinatura = self._assinatura()
            clicar(botao)
            pausa(0.6, 1.2)
            erros = self._erros()
            if self._assinatura() == assinatura or erros:
                repetidas = repetidas + 1 if assinatura == anterior or erros else 1
                anterior = assinatura
                if repetidas >= 3:
                    detalhe = "; ".join(dict.fromkeys(self.sem_resposta)) or "; ".join(erros) or "formulário não avançou"
                    return "travou", detalhe[:300]
            else:
                repetidas, anterior = 0, None
        return "travou", "formulário longo demais"

    def _fechar_confirmacao(self):
        b = esperar(self.drv, xpath="(//dialog|//div[@role='dialog'])//button[contains(@aria-label,'Fechar') or contains(@aria-label,'Dismiss') "
                                    "or normalize-space(.)='Concluído' or normalize-space(.)='Done']", segundos=4)
        if b:
            clicar(b)


def descartar(drv):
    '''Fecha o formulário sem enviar (e confirma "Descartar").'''
    x = esperar(drv, css="dialog[open] button[aria-label^='Fechar'], div[role='dialog'] button[aria-label^='Fechar'], "
                         "div[role='dialog'] button[aria-label^='Dismiss'], div[role='dialog'] button.artdeco-modal__dismiss", segundos=3)
    if x:
        clicar(x)
    conf = esperar(drv, xpath="//button[contains(normalize-space(.),'Descartar') or contains(normalize-space(.),'Discard')]",
                   segundos=3)
    if conf:
        clicar(conf)
    pausa(0.5, 1)
