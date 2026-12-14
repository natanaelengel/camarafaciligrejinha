#!/bin/bash
# Gera o site com os dados da pasta e abre no navegador (sem publicar nada).
cd "$(dirname "$0")"
if [ ! -d .venv ]; then python3 -m venv .venv; fi
source .venv/bin/activate
pip install -q -r requirements.txt
python -m coletor.numeros_painel > /dev/null
python site/gerar_site.py || { echo "Algo deu errado ao gerar o site."; exit 1; }
open public/index.html
echo ""
echo "O site abriu no navegador. Pode fechar esta janela."
