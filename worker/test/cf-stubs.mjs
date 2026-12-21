// Permette di importare i moduli "cloudflare:*" nei test con Node (al posto del runtime Workers).
import { register } from "node:module";

const STUBS = {
  "cloudflare:workers": "export class DurableObject { constructor(ctx, env) { this.ctx = ctx; this.env = env; } }",
  "cloudflare:sockets": "export function connect() { throw new Error('connect non disponibile nei test'); }",
};

const source = `
const STUBS = ${JSON.stringify(STUBS)};
export async function resolve(specifier, context, next) {
  if (specifier in STUBS) return { url: "stub:" + specifier, shortCircuit: true };
  return next(specifier, context);
}
export async function load(url, context, next) {
  if (url.startsWith("stub:")) return { format: "module", source: STUBS[url.slice(5)], shortCircuit: true };
  return next(url, context);
}`;

register("data:text/javascript," + encodeURIComponent(source));
