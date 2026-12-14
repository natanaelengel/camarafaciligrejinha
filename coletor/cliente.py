"""Cliente HTTP "educado": uma requisição por vez, com pausa, identificação e novas tentativas."""
from __future__ import annotations

import random
import time

import requests

from . import config


class Cliente:
    def __init__(self, pausa: float = config.PAUSA_SEGUNDOS):
        self.pausa = pausa
        self.sessao = requests.Session()
        self.sessao.headers.update({
            "User-Agent": config.USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "pt-BR,pt;q=0.9",
        })
        self.ultima_resposta = {}
        self._ultima = 0.0
        self.requisicoes = 0

    def _esperar(self):
        falta = self.pausa + random.uniform(0, self.pausa * 0.3) - (time.monotonic() - self._ultima)
        if falta > 0:
            time.sleep(falta)

    def get(self, url: str, **kw) -> str:
        ultimo_erro = None
        for tentativa in range(4):
            self._esperar()
            try:
                r = self.sessao.get(url, timeout=40, **kw)
                self._ultima = time.monotonic()
                self.requisicoes += 1
                self.ultima_resposta = {"url_pedida": url, "url_final": r.url, "status": r.status_code,
                                        "headers": dict(r.headers), "historico": [h.status_code for h in r.history]}
                if r.status_code in (429, 503):
                    # O servidor pediu calma: espera bem mais antes de tentar de novo.
                    time.sleep(60 * (tentativa + 1))
                    continue
                r.raise_for_status()
                r.encoding = r.apparent_encoding if not r.encoding or r.encoding.lower() == "iso-8859-1" else r.encoding
                return r.text
            except requests.RequestException as e:
                self._ultima = time.monotonic()
                ultimo_erro = e
                time.sleep(10 * (tentativa + 1))
        raise RuntimeError(f"Falhou após várias tentativas: {url} ({ultimo_erro})")
