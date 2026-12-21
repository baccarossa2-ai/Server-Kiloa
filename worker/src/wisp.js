// Relay Internet per il Linux nel browser: protocollo Wisp v1 su WebSocket.
// Il Linux apre connessioni TCP; questo Durable Object le apre davvero verso Internet.
// Cloudflare non permette UDP in uscita, quindi le richieste UDP vengono rifiutate.
import { DurableObject } from "cloudflare:workers";
import { connect } from "cloudflare:sockets";

const T_CONNECT = 1, T_DATA = 2, T_CONTINUE = 3, T_CLOSE = 4;
const BUFFER = 128; // pacchetti che il client può mandare prima di aspettare un CONTINUE
const MAX_STREAMS = 64;
const R_VOLUNTARY = 0x02, R_NETWORK = 0x03, R_INVALID = 0x41, R_UNREACHABLE = 0x42, R_BLOCKED = 0x48;

export class WispRelay extends DurableObject {
  async fetch(request) {
    if (request.headers.get("upgrade") !== "websocket") return new Response("Serve un WebSocket", { status: 426 });
    const pair = new WebSocketPair();
    const ws = pair[1];
    ws.accept();
    // WISP_ALLOW_PRIVATE serve solo per i test in locale (wrangler dev); in produzione resta spento.
    serveWisp(ws, connect, { allowPrivate: this.env.WISP_ALLOW_PRIVATE === "1" });
    return new Response(null, { status: 101, webSocket: pair[0] });
  }
}

// Separato dal Durable Object per poterlo testare con un connect() finto.
export function serveWisp(ws, connectFn, { allowPrivate = false } = {}) {
  const streams = new Map();
  const send = (bytes) => {
    try {
      ws.send(bytes);
    } catch {
      // WebSocket chiuso
    }
  };
  const sendClose = (id, reason) => send(frame(T_CLOSE, id, [reason]));
  const sendContinue = (id) => send(frame(T_CONTINUE, id, u32le(BUFFER)));

  sendContinue(0);

  // I messaggi vengono elaborati uno alla volta, nell'ordine di arrivo (CONNECT prima dei suoi DATA).
  let queue = Promise.resolve();
  ws.addEventListener("message", (ev) => {
    queue = queue.then(() => handle(ev.data)).catch(() => {});
  });

  async function handle(data) {
    if (typeof data === "string") return;
    // Nel runtime Workers i messaggi binari possono arrivare come Blob o come ArrayBuffer.
    const f = new Uint8Array(data instanceof ArrayBuffer ? data : ArrayBuffer.isView(data) ? data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength) : await data.arrayBuffer());
    if (f.length < 5) return;
    const type = f[0];
    const id = new DataView(f.buffer, f.byteOffset).getUint32(1, true);

    if (type === T_CONNECT) {
      if (f.length < 8 || streams.has(id) || id === 0) return;
      if (streams.size >= MAX_STREAMS) return sendClose(id, R_NETWORK);
      const kind = f[5];
      const port = f[6] | (f[7] << 8);
      const host = new TextDecoder().decode(f.subarray(8));
      if (kind !== 1) return sendClose(id, R_INVALID); // solo TCP
      if (!host || port === 0 || (!allowPrivate && isBlocked(host))) return sendClose(id, R_BLOCKED);
      let socket;
      try {
        socket = connectFn({ hostname: host, port });
      } catch {
        return sendClose(id, R_UNREACHABLE);
      }
      const st = { socket, writer: socket.writable.getWriter(), received: 0, closed: false };
      streams.set(id, st);
      pump(id, st);
      return;
    }

    const st = streams.get(id);
    if (!st) return;
    if (type === T_DATA) {
      try {
        await st.writer.write(f.slice(5));
      } catch {
        return finish(id, R_NETWORK);
      }
      if (++st.received % (BUFFER / 2) === 0) sendContinue(id);
    } else if (type === T_CLOSE) {
      finish(id, null);
    }
  }

  ws.addEventListener("close", () => {
    for (const id of [...streams.keys()]) finish(id, null);
  });

  async function pump(id, st) {
    const reader = st.socket.readable.getReader();
    try {
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        for (let i = 0; i < value.length; i += 32768) send(frame(T_DATA, id, value.subarray(i, i + 32768)));
      }
      finish(id, R_VOLUNTARY);
    } catch {
      finish(id, R_NETWORK);
    }
  }

  function finish(id, reason) {
    const st = streams.get(id);
    if (!st || st.closed) return;
    st.closed = true;
    streams.delete(id);
    try {
      st.socket.close();
    } catch {
      // già chiuso
    }
    if (reason !== null) sendClose(id, reason);
  }
}

// Niente reti private o locali: il relay serve solo per Internet.
export function isBlocked(host) {
  const h = host.toLowerCase();
  if (h === "localhost" || h.endsWith(".local") || h.endsWith(".internal")) return true;
  const m = h.match(/^(\d+)\.(\d+)\.(\d+)\.(\d+)$/);
  if (!m) return false;
  const [a, b] = [Number(m[1]), Number(m[2])];
  return a === 0 || a === 10 || a === 127 || a >= 224 || (a === 169 && b === 254) || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || (a === 100 && b >= 64 && b <= 127);
}

function frame(type, id, payload) {
  const out = new Uint8Array(5 + payload.length);
  out[0] = type;
  new DataView(out.buffer).setUint32(1, id, true);
  out.set(payload, 5);
  return out;
}

function u32le(n) {
  return [n & 0xff, (n >>> 8) & 0xff, (n >>> 16) & 0xff, (n >>> 24) & 0xff];
}
