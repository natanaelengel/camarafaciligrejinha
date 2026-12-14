#!/bin/bash
# Coleta diária do Câmara Fácil, rodada pelo próprio Mac (os sites da Câmara recusam servidores de fora do Brasil).
# Instalada por instalar_coleta_automatica.command. Roda às 03:17; se o Mac estiver dormindo, roda quando acordar.
# Resultado: envia os dados novos ao GitHub, que gera e publica o site sozinho.
set -u
PASTA="$HOME/CamaraFacilColeta"
LOG="$PASTA/coleta_automatica.log"
CHAVE="$HOME/.ssh/camarafacil_deploy"
export GIT_SSH_COMMAND="ssh -i $CHAVE -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"
avisar() { osascript -e "display notification \"$1\" with title \"Câmara Fácil\"" >/dev/null 2>&1 || true; }

cd "$PASTA/repo" || { avisar "Pasta da coleta não encontrada"; exit 1; }
{
  echo "===== $(date '+%d/%m/%Y %H:%M') ====="
  caffeinate -i -w $$ &
  git pull --rebase --quiet origin main || { echo "Falha ao atualizar do GitHub"; avisar "Coleta: falha ao atualizar do GitHub"; exit 1; }
  source "$PASTA/.venv/bin/activate"
  pip install -q -r requirements.txt
  cp dados/export/numeros_painel.json /tmp/camarafacil_anterior.json 2>/dev/null
  if ! python -m coletor.coletar; then echo "Coleta falhou"; avisar "A coleta falhou. Veja coleta_automatica.log"; exit 1; fi
  python -m coletor.numeros_painel > /dev/null
  if ! python site/conferir_coleta.py /tmp/camarafacil_anterior.json dados/export/numeros_painel.json; then
    git checkout -- dados; avisar "Coleta suspeita: o site não foi atualizado"; exit 1
  fi
  date -u +"%Y-%m-%dT%H:%MZ" > dados/ultima_verificacao.txt
  git add dados
  git -c user.name="coletor" -c user.email="coletor@users.noreply.github.com" commit -q -m "Dados atualizados em $(date +%F)" || true
  git push --quiet origin main || { echo "Falha ao enviar ao GitHub"; avisar "Coleta: falha ao enviar ao GitHub"; exit 1; }
  echo "Pronto."
} >> "$LOG" 2>&1
