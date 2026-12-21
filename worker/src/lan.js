// "Rete Kiloa": switch Ethernet virtuale (Durable Object). Ogni Linux nel browser invia i suoi
// frame Ethernet via WebSocket; lo switch li inoltra agli altri, quindi tra le macchine passa
// qualsiasi traffico, UDP compreso. Assegna anche gli indirizzi IP (DHCP, rete 10.77.0.0/24).
import { DurableObject } from "cloudflare:workers";

const GW_MAC = [0x52, 0x54, 0x00, 0x77, 0x00, 0x01];
const GW_IP = [10, 77, 0, 1];
const NET = [10, 77, 0];
const LEASE_SECONDS = 86400;

export class LanSwitch extends DurableObject {
  async fetch(request) {
    if (request.headers.get("upgrade") !== "websocket") return new Response("Serve un WebSocket", { status: 426 });
    const pair = new WebSocketPair();
    // Ibernazione: il Durable Object dorme (e non consuma) quando nessuno trasmette.
    this.ctx.acceptWebSocket(pair[1]);
    return new Response(null, { status: 101, webSocket: pair[0] });
  }

  async webSocketMessage(ws, message) {
    if (typeof message === "string") return;
    const frame = new Uint8Array(message);
    if (frame.length < 14 || frame.length > 1600) return;

    const src = macToString(frame.subarray(6, 12));
    const att = ws.deserializeAttachment() || {};
    if (att.mac !== src) ws.serializeAttachment({ ...att, mac: src });

    const dhcp = parseDhcp(frame);
    if (dhcp) {
      const reply = await this.dhcpReply(dhcp);
      if (reply) ws.send(reply);
      return;
    }

    const dst = frame.subarray(0, 6);
    const broadcast = (dst[0] & 1) === 1; // broadcast o multicast
    const dstMac = macToString(dst);
    for (const other of this.ctx.getWebSockets()) {
      if (other === ws) continue;
      if (broadcast || (other.deserializeAttachment() || {}).mac === dstMac) {
        try {
          other.send(frame);
        } catch {
          // il destinatario si è appena disconnesso
        }
      }
    }
  }

  async webSocketClose(ws, code) {
    try {
      ws.close(code === 1005 ? 1000 : code, "chiuso");
    } catch {
      // già chiuso
    }
  }

  async webSocketError() {}

  async dhcpReply(req) {
    // 1 = DISCOVER -> OFFER (2), 3 = REQUEST -> ACK (5)
    if (req.type !== 1 && req.type !== 3) return null;
    const ip = await this.ipFor(req.mac);
    return buildDhcpReply(req, ip, req.type === 1 ? 2 : 5);
  }

  async ipFor(mac) {
    const known = await this.ctx.storage.get(`ip:${mac}`);
    if (known) return known;
    let next = (await this.ctx.storage.get("next")) || 2;
    const ip = [...NET, next];
    next = next >= 254 ? 2 : next + 1; // oltre 253 macchine si ricomincia
    await this.ctx.storage.put({ [`ip:${mac}`]: ip, next });
    return ip;
  }
}

function macToString(b) {
  return [...b].map((x) => x.toString(16).padStart(2, "0")).join(":");
}

// Riconosce una richiesta DHCP (IPv4/UDP verso la porta 67) e ne estrae ciò che serve.
export function parseDhcp(f) {
  if (f.length < 14 + 20 + 8 + 240) return null;
  if (f[12] !== 0x08 || f[13] !== 0x00) return null; // non IPv4
  const ihl = (f[14] & 0x0f) * 4;
  if (f[14 + 9] !== 17) return null; // non UDP
  const udp = 14 + ihl;
  const dport = (f[udp + 2] << 8) | f[udp + 3];
  if (dport !== 67) return null;
  const b = udp + 8;
  if (f.length < b + 240 || f[b] !== 1) return null; // op deve essere BOOTREQUEST
  if (f[b + 236] !== 99 || f[b + 237] !== 130 || f[b + 238] !== 83 || f[b + 239] !== 99) return null;
  let type = 0;
  for (let i = b + 240; i < f.length; ) {
    const code = f[i];
    if (code === 255) break;
    if (code === 0) {
      i++;
      continue;
    }
    const len = f[i + 1];
    if (code === 53) type = f[i + 2];
    i += 2 + len;
  }
  return {
    type,
    xid: f.slice(b + 4, b + 8),
    flags: f.slice(b + 10, b + 12),
    chaddr: f.slice(b + 28, b + 44),
    mac: macToString(f.subarray(b + 28, b + 34)),
  };
}

export function buildDhcpReply(req, ip, msgType) {
  const options = [
    53, 1, msgType,
    54, 4, ...GW_IP,
    51, 4, ...u32(LEASE_SECONDS),
    1, 4, 255, 255, 255, 0,
    28, 4, NET[0], NET[1], NET[2], 255,
    255,
  ];
  const bootp = new Uint8Array(240 + options.length);
  bootp[0] = 2; // BOOTREPLY
  bootp[1] = 1;
  bootp[2] = 6;
  bootp.set(req.xid, 4);
  bootp.set(req.flags, 10);
  bootp.set(ip, 16); // yiaddr
  bootp.set(GW_IP, 20); // siaddr
  bootp.set(req.chaddr, 28);
  bootp.set([99, 130, 83, 99], 236);
  bootp.set(options, 240);

  const udpLen = 8 + bootp.length;
  const ipLen = 20 + udpLen;
  const frame = new Uint8Array(14 + ipLen);
  frame.fill(0xff, 0, 6); // broadcast: il client non ha ancora un IP
  frame.set(GW_MAC, 6);
  frame[12] = 0x08;
  frame[13] = 0x00;
  const ipH = frame.subarray(14, 34);
  ipH.set([0x45, 0, ipLen >> 8, ipLen & 0xff, 0, 0, 0, 0, 64, 17, 0, 0, ...GW_IP, 255, 255, 255, 255]);
  const sum = checksum(ipH);
  ipH[10] = sum >> 8;
  ipH[11] = sum & 0xff;
  frame.set([0, 67, 0, 68, udpLen >> 8, udpLen & 0xff, 0, 0], 34); // checksum UDP 0 = non usato (ammesso in IPv4)
  frame.set(bootp, 42);
  return frame;
}

function u32(n) {
  return [(n >>> 24) & 0xff, (n >>> 16) & 0xff, (n >>> 8) & 0xff, n & 0xff];
}

function checksum(bytes) {
  let s = 0;
  for (let i = 0; i < bytes.length; i += 2) s += (bytes[i] << 8) | (bytes[i + 1] || 0);
  while (s >> 16) s = (s & 0xffff) + (s >> 16);
  return ~s & 0xffff;
}
