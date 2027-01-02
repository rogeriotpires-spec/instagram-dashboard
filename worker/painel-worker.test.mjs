// Teste do agendador do Worker: node worker/painel-worker.test.mjs
// Simula o KV e o GitHub e confere quais ações disparam em cada horário de Brasília.
import assert from "node:assert/strict";
import { readFileSync, writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const src = readFileSync(new URL("./painel-worker.js", import.meta.url), "utf8");
const dir = mkdtempSync(join(tmpdir(), "worker-"));
const file = join(dir, "w.mjs");
writeFileSync(file, src);
const worker = (await import(pathToFileURL(file).href)).default;

function ambiente(config) {
  const kv = new Map(config ? [["config", JSON.stringify(config)]] : []);
  const disparos = [];
  const env = {
    GH_TOKEN: "x", PAINEL_KEY: "k",
    AGENDA: {
      get: async (k) => (kv.has(k) ? kv.get(k) : null),
      put: async (k, v) => { kv.set(k, v); },
    },
  };
  globalThis.fetch = async (url, init = {}) => {
    if (String(url).endsWith("/dispatches")) {
      disparos.push({ wf: String(url).split("/workflows/")[1].split("/")[0], body: JSON.parse(init.body) });
      return new Response(null, { status: 204 });
    }
    return new Response(JSON.stringify({ workflow_runs: [] }), { status: 200 });
  };
  return { env, kv, disparos };
}
const RealDate = Date;
async function tique(amb, isoUTC) {
  const fixo = new RealDate(isoUTC).getTime();
  globalThis.Date = class extends RealDate {
    constructor(...a) { super(...(a.length ? a : [fixo])); }
    static now() { return fixo; }
  };
  const esperas = [];
  await worker.scheduled({}, amb.env, { waitUntil: (p) => esperas.push(p) });
  await Promise.all(esperas);
  globalThis.Date = RealDate;
}

// 1) padrão: 8h15 BRT de quarta = 11h15 UTC dispara a cadeia da manhã
let a = ambiente(null);
await tique(a, "2026-12-02T11:15:00Z");
assert.deepEqual(a.disparos.map((d) => d.wf), ["manha.yml"]);
assert.deepEqual(a.disparos[0].body.inputs, { agendado: "sim", ensaio: "nao", somente_se_faltar: "nao" });
await tique(a, "2026-12-02T11:20:00Z");
assert.equal(a.disparos.length, 1);
// 9h05 BRT = 12h05 UTC: nova tentativa só do que faltar
await tique(a, "2026-12-02T12:05:00Z");
assert.equal(a.disparos.filter((d) => d.wf === "manha.yml").length, 2);
assert.deepEqual(a.disparos.filter((d) => d.wf === "manha.yml")[1].body.inputs, { agendado: "sim", ensaio: "nao", somente_se_faltar: "sim" });

// 2) sábado não tem cadeia da manhã
a = ambiente(null);
await tique(a, "2026-12-05T11:15:00Z");
await tique(a, "2026-12-05T12:05:00Z");
assert.equal(a.disparos.filter((d) => d.wf === "manha.yml").length, 0);

// 3) coleta de hora em hora: 10h35 e 11h35 BRT disparam, cada uma uma vez, como coleta rápida
a = ambiente(null);
await tique(a, "2026-12-02T13:35:00Z");
await tique(a, "2026-12-02T13:40:00Z");
await tique(a, "2026-12-02T14:35:00Z");
const col = a.disparos.filter((d) => d.wf === "coleta-instagram.yml");
assert.equal(col.length, 2);
assert.deepEqual(col[0].body.inputs, { agendado: "sim", completa: "false" });

// 4) 4h20 BRT: coleta completa com completa=true
a = ambiente(null);
await tique(a, "2026-12-02T07:20:00Z");
assert.deepEqual(a.disparos.map((d) => [d.wf, d.body.inputs.completa]), [["coleta-instagram.yml", "true"]]);

// 5) 19h40 e 5h não disparam mais pauta nem notícias separadas
a = ambiente(null);
await tique(a, "2026-12-02T22:40:00Z");
assert.deepEqual(a.disparos.map((d) => d.wf).filter((w) => w !== "coleta-instagram.yml"), []);
a = ambiente(null);
await tique(a, "2026-12-02T08:00:00Z");
assert.equal(a.disparos.filter((d) => d.wf === "noticias.yml").length, 0);

// 6) agenda antiga com notícias às 9h30 e 18h: não dispara mais
a = ambiente([
  { id: "ed-meio-dia", job: "noticias", hora: "09:30", dias: [0, 1, 2, 3, 4, 5, 6], ativo: true },
  { id: "ed-noite", job: "noticias", hora: "18:00", dias: [0, 1, 2, 3, 4, 5, 6], ativo: true },
]);
await tique(a, "2026-12-02T12:30:00Z");
await tique(a, "2026-12-02T21:00:00Z");
assert.equal(a.disparos.length, 0);

// 7) nenhum horário do padrão fica fora da validação
a = ambiente(null);
const r = await worker.fetch(new Request("https://w/agenda/ler", { method: "POST", headers: { "X-Painel-Key": "k" }, body: "{}" }), a.env);
const j = await r.json();
assert.equal(r.status, 200);
assert.ok(j.itens.length >= 8 && j.jobs.manha);
const salvo = await worker.fetch(new Request("https://w/agenda/salvar", { method: "POST", headers: { "X-Painel-Key": "k" }, body: JSON.stringify({ itens: j.itens }) }), a.env);
assert.equal(salvo.status, 200);
// 8) clique no botão devolve o run_id da execução criada por ele; /status lê com o token do Worker
{
  const pedidos = [];
  const env = { GH_TOKEN: "x", PAINEL_KEY: "k" };
  const criado = new Date(Date.now() + 1000).toISOString();
  globalThis.fetch = async (url, init = {}) => {
    const u = String(url);
    pedidos.push(u);
    if (u.endsWith("/dispatches")) return new Response(null, { status: 204 });
    if (u.includes("/actions/runs/777")) return new Response(JSON.stringify({ id: 777, path: ".github/workflows/noticias.yml", status: "in_progress", conclusion: null, created_at: criado }), { status: 200 });
    if (u.includes("/actions/runs/888")) return new Response(JSON.stringify({ id: 888, path: ".github/workflows/pautas.yml", status: "completed" }), { status: 200 });
    if (u.includes("event=workflow_dispatch")) return new Response(JSON.stringify({ workflow_runs: [{ id: 777, created_at: criado, status: "queued" }] }), { status: 200 });
    return new Response(JSON.stringify({ workflow_runs: [{ id: 700, created_at: "2026-12-01T10:00:00Z", status: "completed", conclusion: "success" }] }), { status: 200 });
  };
  const post = (rota, corpo, chave = "k") => worker.fetch(new Request("https://w" + rota, { method: "POST", headers: { "X-Painel-Key": chave }, body: JSON.stringify(corpo) }), env);
  const rr = await post("/run", { job: "noticias" });
  const jr = await rr.json();
  assert.equal(rr.status, 200);
  assert.equal(jr.run_id, 777);
  const st = await (await post("/status", { wf: "noticias.yml", run_id: 777 })).json();
  assert.equal(st.run.id, 777);
  assert.equal(st.run.status, "in_progress");
  assert.equal((await post("/status", { wf: "noticias.yml", run_id: 888 })).status, 400); // run de outro workflow
  assert.equal((await post("/status", { wf: "../segredo" })).status, 400);
  assert.equal((await post("/status", { wf: "noticias.yml" }, "errada")).status, 401);
  const ult = await (await post("/status", { job: "noticias" })).json();
  assert.equal(ult.run.id, 700);
  const depois = await (await post("/status", { wf: "noticias.yml", since: "2026-12-02T00:00:00Z" })).json();
  assert.equal(depois.run, null);
}
console.log("painel-worker: ok");
