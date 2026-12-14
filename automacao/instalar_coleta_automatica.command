#!/bin/bash
# Instala a coleta diária automática do Câmara Fácil neste Mac. Pode rodar de novo sem problema.
PASTA="$HOME/CamaraFacilColeta"
CHAVE="$HOME/.ssh/camarafacil_deploy"
ORIGEM="$(cd "$(dirname "$0")/.." && pwd)"
REPO_HTTPS="https://github.com/natanaelengel/camarafaciligrejinha.git"
REPO_SSH="git@github.com:natanaelengel/camarafaciligrejinha.git"
PLIST="$HOME/Library/LaunchAgents/com.camarafacil.coleta.plist"
echo "== Câmara Fácil: instalando a coleta automática =="
mkdir -p "$PASTA" "$HOME/.ssh"; chmod 700 "$HOME/.ssh"

# 1. Chave só deste projeto, para o Mac poder enviar os dados ao GitHub.
if [ ! -f "$CHAVE" ]; then
  ssh-keygen -t ed25519 -N "" -C "camarafacil-coleta-mac" -f "$CHAVE" >/dev/null
fi
cp "$CHAVE.pub" "$ORIGEM/automacao/chave_publica.txt"
pbcopy < "$CHAVE.pub"
echo ""
echo "Chave pública criada e copiada (também salva em automacao/chave_publica.txt)."
echo "Ela precisa estar cadastrada no GitHub como Deploy key COM permissão de escrita."

# 2. Cópia do repositório só para a coleta.
if [ ! -d "$PASTA/repo/.git" ]; then
  git clone --quiet "$REPO_HTTPS" "$PASTA/repo" || { echo "Não consegui baixar o repositório."; exit 1; }
fi
git -C "$PASTA/repo" remote set-url --push origin "$REPO_SSH"
[ -f "$ORIGEM/contato.txt" ] && cp "$ORIGEM/contato.txt" "$PASTA/repo/contato.txt"
cp "$ORIGEM/automacao/coleta_diaria.sh" "$PASTA/coleta_diaria.sh"; chmod +x "$PASTA/coleta_diaria.sh"
if [ ! -d "$PASTA/.venv" ]; then python3 -m venv "$PASTA/.venv"; fi
"$PASTA/.venv/bin/pip" install -q -r "$PASTA/repo/requirements.txt"

# 3. Testa o envio ao GitHub (só funciona depois de a chave estar cadastrada).
echo ""
echo "Testando o acesso de escrita ao GitHub..."
until GIT_SSH_COMMAND="ssh -i $CHAVE -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new" git -C "$PASTA/repo" push --dry-run --quiet origin main 2>/dev/null; do
  echo "Ainda sem acesso. Cadastre a chave (ou peça ao Claude) e aperte Enter para testar de novo."
  read -r
done
echo "Acesso OK."

# 4. Agenda: todo dia às 03:17 (se o Mac estiver dormindo, roda quando acordar).
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.camarafacil.coleta</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$PASTA/coleta_diaria.sh</string></array>
<key>StartCalendarInterval</key><dict><key>Hour</key><integer>3</integer><key>Minute</key><integer>17</integer></dict>
<key>StandardOutPath</key><string>$PASTA/launchd.log</string>
<key>StandardErrorPath</key><string>$PASTA/launchd.log</string>
</dict></plist>
PL
launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo ""
echo "Pronto! A coleta roda sozinha todo dia às 03:17."
echo "Registro: $PASTA/coleta_automatica.log"
echo "Para rodar agora (opcional): bash \"$PASTA/coleta_diaria.sh\""
echo "Pode fechar esta janela."
