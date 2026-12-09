'''
Chrome controlado pelo robô, com utilidades para achar, clicar e digitar.
'''

import os
import random
import time

from selenium import webdriver
from selenium.common.exceptions import (ElementClickInterceptedException, ElementNotInteractableException,
                                        StaleElementReferenceException, WebDriverException)
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webelement import WebElement


def abrir_chrome(pasta_perfil: str, invisivel: bool = False, binario: str | None = None,
                 driver_path: str | None = None) -> webdriver.Chrome:
    '''Abre um Chrome com perfil próprio (o login do LinkedIn fica salvo nele).'''
    os.makedirs(pasta_perfil, exist_ok=True)
    op = webdriver.ChromeOptions()
    op.add_argument(f"--user-data-dir={os.path.abspath(pasta_perfil)}")
    op.add_argument("--lang=pt-BR")
    op.add_argument("--window-size=1280,900")
    op.add_argument("--disable-blink-features=AutomationControlled")
    op.add_argument("--no-first-run")
    op.add_argument("--no-default-browser-check")
    op.add_experimental_option("excludeSwitches", ["enable-automation"])
    op.add_experimental_option("prefs", {"intl.accept_languages": "pt-BR,pt", "credentials_enable_service": False})
    if invisivel:
        op.add_argument("--headless=new")
    if binario or os.environ.get("CANDIDATURA_CHROME"):
        op.binary_location = binario or os.environ["CANDIDATURA_CHROME"]
    if os.name != "nt" and os.geteuid() == 0:   # Linux como root (servidor/teste)
        op.add_argument("--no-sandbox")
    servico = None
    caminho = driver_path or os.environ.get("CANDIDATURA_CHROMEDRIVER")
    if caminho:
        from selenium.webdriver.chrome.service import Service
        servico = Service(caminho)
    drv = webdriver.Chrome(options=op, service=servico) if servico else webdriver.Chrome(options=op)
    drv.set_page_load_timeout(60)
    return drv


def pausa(minimo: float = 0.6, maximo: float = 1.6):
    time.sleep(random.uniform(minimo, maximo))


def visiveis(elementos) -> list[WebElement]:
    saida = []
    for e in elementos:
        try:
            if e.is_displayed():
                saida.append(e)
        except StaleElementReferenceException:
            continue
    return saida


def achar(raiz, css: str = None, xpath: str = None) -> list[WebElement]:
    try:
        if css:
            return visiveis(raiz.find_elements(By.CSS_SELECTOR, css))
        return visiveis(raiz.find_elements(By.XPATH, xpath))
    except WebDriverException:
        return []


def esperar(raiz, css: str = None, xpath: str = None, segundos: float = 10) -> WebElement | None:
    fim = time.time() + segundos
    while time.time() < fim:
        el = achar(raiz, css, xpath)
        if el:
            return el[0]
        time.sleep(0.3)
    return None


def _driver(el_ou_driver):
    return el_ou_driver if hasattr(el_ou_driver, "execute_script") else el_ou_driver.parent


def rolar_ate(el: WebElement):
    try:
        _driver(el).execute_script("arguments[0].scrollIntoView({block:'center'});", el)
    except WebDriverException:
        pass


def clicar(el: WebElement) -> bool:
    rolar_ate(el)
    try:
        el.click()
        return True
    except (ElementClickInterceptedException, ElementNotInteractableException):
        try:
            _driver(el).execute_script("arguments[0].click();", el)
            return True
        except WebDriverException:
            return False
    except (StaleElementReferenceException, WebDriverException):
        return False


def digitar(el: WebElement, texto: str, limpar: bool = True):
    '''Digita com pequenas pausas, como uma pessoa.'''
    rolar_ate(el)
    if limpar:
        try:
            el.clear()
        except WebDriverException:
            pass
        try:
            if el.get_attribute("value"):
                from selenium.webdriver.common.keys import Keys
                el.send_keys(Keys.CONTROL, "a")
                el.send_keys(Keys.DELETE)
        except WebDriverException:
            pass
    texto = str(texto)
    if len(texto) > 20:       # texto longo: de uma vez
        el.send_keys(texto)
        return
    for ch in texto:
        el.send_keys(ch)
        time.sleep(random.uniform(0.02, 0.08))


def texto(el: WebElement | None) -> str:
    if el is None:
        return ""
    try:
        return (el.text or el.get_attribute("textContent") or "").strip()
    except WebDriverException:
        return ""
