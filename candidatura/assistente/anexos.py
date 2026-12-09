'''
Anexa o currículo (e a carta de apresentação, se você tiver uma) em todo campo
de arquivo que aparecer na candidatura.

- Campo de currículo/CV/resume (ou sem nome claro)  -> currículo
- Campo de carta de apresentação / cover letter     -> carta (só se configurada)
- Outros (portfólio, certificado, foto, documento)  -> não anexa nada (não dá para adivinhar)
- Se o arquivo já aparece na lista do LinkedIn, não envia de novo (evita duplicar).
'''

import os

from .texto import tem, normalizar

CURRICULO = ("curriculo", "curriculum", "curriculum vitae", "cv", "resume", "resumé", "upload resume",
             "carregar curriculo", "anexar curriculo", "anexe seu curriculo")
CARTA = ("carta de apresentacao", "carta", "cover letter", "cover", "motivation letter", "carta de motivacao")
OUTROS = ("portfolio", "portifolio", "certificado", "certificate", "diploma", "foto", "photo", "imagem",
          "documento", "document", "rg", "cpf", "comprovante", "historico", "transcript", "laudo", "work sample")


def classificar(texto_do_campo: str) -> str:
    '''"curriculo", "carta" ou "outro".'''
    t = normalizar(texto_do_campo)
    if tem(t, *CARTA):
        return "carta"
    if tem(t, *CURRICULO):
        return "curriculo"
    if tem(t, *OUTROS):
        return "outro"
    return "curriculo"   # o único arquivo que o Easy Apply pede sem dizer o quê é o currículo


def ja_enviado(caminho: str, texto_da_tela: str) -> bool:
    '''O LinkedIn lista os currículos já enviados pelo nome do arquivo.'''
    nome = os.path.basename(caminho or "")
    return bool(nome) and normalizar(nome) in normalizar(texto_da_tela)
