const ALLOWED_KEYS = new Set(["wiki", "kits", "skill-tree"]);
const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, PUT, POST, DELETE, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, X-Admin-Code",
  "Access-Control-Max-Age": "86400",
};

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { ...cors, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
  });
}

function sameSecret(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

function validPayload(key, payload) {
  if (key === "wiki") {
    return Array.isArray(payload) && payload.length <= 2000 && payload.every(x =>
      x && typeof x === "object" && typeof x.n === "string" && typeof x.c === "string");
  }
  if (key === "kits") return Array.isArray(payload) && payload.length <= 500 && payload.every(x =>
    Array.isArray(x) && x.length >= 6 && x.length <= 7);
  if (key === "skill-tree") {
    let count = 0;
    const ids = new Set();
    function validNodes(nodes, depth) {
      if (!Array.isArray(nodes) || depth > 8) return false;
      return nodes.every(node => {
        if (!node || typeof node !== "object" || typeof node.id !== "string" || !node.id || ids.has(node.id) ||
            typeof node.title !== "string" || !node.title.trim() || node.title.length > 160 ||
            !Array.isArray(node.children) || ++count > 1500) return false;
        ids.add(node.id);
        for (const field of ["summary", "unlock", "cost", "source"]) {
          if (node[field] !== undefined && (typeof node[field] !== "string" || node[field].length > 12000)) return false;
        }
        if (node.aliases !== undefined && (!Array.isArray(node.aliases) || node.aliases.length > 40 || !node.aliases.every(x => typeof x === "string" && x.length <= 160))) return false;
        return validNodes(node.children, depth + 1);
      });
    }
    return Array.isArray(payload) && payload.length <= 100 && validNodes(payload, 0);
  }
  return false;
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
    const url = new URL(request.url);
    const match = /^\/state\/([a-z-]+)$/.exec(url.pathname);
    if (match && ALLOWED_KEYS.has(match[1]) && request.method === "GET") {
      const saved = await env.BFH_STATE.get(`bfh:${match[1]}`, "json");
      return json(saved || { payload: null, updated_at: null });
    }
    if (url.pathname === "/verify" && request.method === "POST") {
      if (!env.ADMIN_CODE) return json({ error: "ADMIN_CODE is not configured." }, 503);
      let body;
      try { body = await request.json(); } catch { return json({ error: "Invalid JSON." }, 400); }
      return sameSecret(body.code, env.ADMIN_CODE)
        ? json({ ok: true })
        : json({ error: "Code admin incorrect." }, 401);
    }
    if (match && ALLOWED_KEYS.has(match[1]) && request.method === "DELETE") {
      if (!env.ADMIN_CODE) return json({ error: "ADMIN_CODE is not configured." }, 503);
      if (!sameSecret(request.headers.get("X-Admin-Code"), env.ADMIN_CODE)) {
        return json({ error: "Code admin incorrect." }, 401);
      }
      const saved = { payload: null, updated_at: new Date().toISOString() };
      await env.BFH_STATE.put(`bfh:${match[1]}`, JSON.stringify(saved));
      return json({ ok: true, updated_at: saved.updated_at });
    }
    if (match && ALLOWED_KEYS.has(match[1]) && request.method === "PUT") {
      if (!env.ADMIN_CODE) return json({ error: "ADMIN_CODE is not configured." }, 503);
      if (!sameSecret(request.headers.get("X-Admin-Code"), env.ADMIN_CODE)) {
        return json({ error: "Code admin incorrect." }, 401);
      }
      const text = await request.text();
      if (text.length > 1_000_000) return json({ error: "Payload too large." }, 413);
      let body;
      try { body = JSON.parse(text); } catch { return json({ error: "Invalid JSON." }, 400); }
      if (!validPayload(match[1], body.payload)) return json({ error: "Invalid shared data." }, 422);
      const saved = { payload: body.payload, updated_at: new Date().toISOString() };
      await env.BFH_STATE.put(`bfh:${match[1]}`, JSON.stringify(saved));
      return json({ ok: true, updated_at: saved.updated_at });
    }
    return json({ error: "Not found." }, 404);
  },
};
