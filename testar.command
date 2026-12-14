#!/bin/bash
# Câmara Fácil Igrejinha — teste rápido do coletor (lê no máximo 15 páginas de cada tipo)
cd "$(dirname "$0")" || exit 1
if [ ! -s contato.txt ]; then
  echo "O coletor se identifica para a Câmara com um e-mail de contato."
  read -r -p "Digite o e-mail de contato e tecle Enter: " CONTATO
  [ -n "$CONTATO" ] && echo "$CONTATO" > contato.txt && echo "Contato salvo em contato.txt."
fi
{
  echo "=== Teste iniciado em $(date) ==="
  if [ ! -d .venv ]; then
    echo "Criando ambiente Python..."
    python3 -m venv .venv || { echo "ERRO: python3 não encontrado"; exit 1; }
  fi
  source .venv/bin/activate
  pip install -q -r requirements.txt pytest && echo "Bibliotecas instaladas."
  python -m pytest -q testes -p no:cacheprovider
  python -m coletor.coletar --limite 15
  echo "=== Teste terminado em $(date) — código $? ==="
} 2>&1 | tee teste.log
echo
echo "Pode fechar esta janela."
