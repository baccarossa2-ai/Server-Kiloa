// Script servito a /_k/udp.sh: si lancia dal terminale del desktop della VM.
// RunPod non apre porte UDP pubbliche, quindi la VM entra in una rete privata Tailscale
// (modalità userspace, niente permessi speciali). I tuoi dispositivi nella stessa rete
// raggiungono la VM al suo IP 100.x.y.z, anche via UDP.
export const UDP_SCRIPT = `#!/usr/bin/env bash
set -euo pipefail
STATE=/config/tailscale            # su /config: sopravvive allo spegnimento della VM

if ! command -v tailscaled >/dev/null 2>&1; then
  echo "Installo Tailscale..."
  curl -fsSL https://tailscale.com/install.sh | sudo sh
fi

sudo mkdir -p "$STATE"
if ! pgrep -x tailscaled >/dev/null; then
  sudo sh -c "nohup tailscaled --tun=userspace-networking --statedir=$STATE --socks5-server=localhost:1055 --outbound-http-proxy-listen=localhost:1055 >$STATE/tailscaled.log 2>&1 &"
  sleep 3
fi

# La prima volta stampa un link: aprilo e accedi al tuo account Tailscale.
sudo tailscale up --hostname=kiloa-vm
echo
echo "Fatto. IP privato della VM nella tua rete Tailscale:"
tailscale ip -4
echo "Nota: Tailscale va rilanciato con questo stesso comando dopo ogni riaccensione della VM."
`;
