// Jersey Junkers® — guide requests inbox (admin only), used by /dashboard/guide-requests/
// GET  /api/guide-requests                             → { requests: [...] } newest first
// POST { action:"status", id, status }                 → "new" | "planned" | "declined"
// POST { action:"published", ids:[...], url }          → emails each requester who asked (once),
//        through ZAPIER_HOOK_GUIDE_PUBLISHED {email, topic, url}, then deletes the email
// POST { action:"delete", id }                         → removes the request
// Emails still unsent after 365 days are deleted whenever the inbox is opened.
import { createHash } from "node:crypto";
import { getStore } from "@netlify/blobs";

const json = (body, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", "cache-control": "no-store", "x-robots-tag": "noindex" } });
const tok = (prefix, pw) => (pw ? createHash("sha256").update(prefix + pw).digest("hex") : null);
const cookieVal = (req, name) => ((req.headers.get("cookie") || "").match(new RegExp(`(?:^|;\\s*)${name}=([a-f0-9]{64})`)) || [])[1];
const YEAR = 365 * 24 * 3600 * 1000;
const STATUSES = ["new", "planned", "declined", "published"];

async function all(store) {
  const { blobs } = await store.list({ prefix: "req/" });
  const rows = (await Promise.all(blobs.map((b) => store.get(b.key, { type: "json" })))).filter(Boolean);
  return rows.sort((a, b) => b.created.localeCompare(a.created));
}

export default async (req) => {
  const admin = tok("jj-admin:", process.env.DASHBOARD_ADMIN_PASSWORD);
  if (!admin || cookieVal(req, "jj_admin") !== admin) return json({ error: "unauthorized" }, 401);
  const store = getStore("guide-requests");

  if (req.method === "GET") {
    const rows = await all(store);
    const now = Date.now();
    for (const r of rows) {
      if (r.email && now - Date.parse(r.created) > YEAR) {
        delete r.email; r.email_expired = true;
        await store.setJSON(`req/${r.id}`, r);
      }
    }
    return json({ requests: rows.map((r) => ({ ...r, email: r.email ? r.email.replace(/^(.).*(@.*)$/, "$1•••$2") : null })) });
  }
  if (req.method !== "POST") return json({ error: "method not allowed" }, 405);

  let body;
  try { body = await req.json(); } catch { return json({ error: "bad request" }, 400); }

  if (body.action === "status") {
    const r = await store.get(`req/${body.id}`, { type: "json" });
    if (!r) return json({ error: "not found" }, 404);
    if (!STATUSES.includes(body.status) || body.status === "published") return json({ error: "bad status" }, 400);
    r.status = body.status;
    await store.setJSON(`req/${r.id}`, r);
    return json({ ok: true });
  }

  if (body.action === "delete") {
    await store.delete(`req/${body.id}`);
    return json({ ok: true });
  }

  if (body.action === "published") {
    const url = String(body.url || "").trim();
    if (!/^https:\/\/(www\.)?jerseyjunkers\.com\/guides\/[a-z0-9/-]+\/?$/.test(url)) return json({ error: "Use the live guide URL, like https://www.jerseyjunkers.com/guides/piano-removal-cost/" }, 400);
    const hook = process.env.ZAPIER_HOOK_GUIDE_PUBLISHED;
    const ids = Array.isArray(body.ids) ? body.ids.slice(0, 200) : [];
    let sent = 0, failed = 0;
    for (const id of ids) {
      const r = await store.get(`req/${id}`, { type: "json" });
      if (!r) continue;
      if (r.email) {
        if (!hook) return json({ error: "ZAPIER_HOOK_GUIDE_PUBLISHED is not set, so no email can be sent." }, 503);
        try {
          const res = await fetch(hook, { method: "POST", headers: { "content-type": "application/json" },
            body: JSON.stringify({ email: r.email, topic: r.topic, url }) });
          if (!res.ok) throw new Error(String(res.status));
          delete r.email; r.notified_at = new Date().toISOString(); sent++;
        } catch { failed++; continue; }
      }
      r.status = "published"; r.published_url = url;
      await store.setJSON(`req/${r.id}`, r);
    }
    return json({ ok: failed === 0, sent, failed });
  }
  return json({ error: "unknown action" }, 400);
};

export const config = { path: "/api/guide-requests" };
