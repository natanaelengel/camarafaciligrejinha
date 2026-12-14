#!/bin/bash
# Câmara Fácil Igrejinha — coleta (primeira carga completa ou atualização diária).
# Deixe o Mac ligado na tomada. Se for interrompida, rode de novo: continua de onde parou.
cd "$(dirname "$0")" || exit 1
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt
caffeinate -i python -m coletor.coletar 2>&1 | tee -a coleta.log
echo
echo "Pode fechar esta janela."
