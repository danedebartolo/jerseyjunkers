// GET /api/job-route?k=<token>&jobs=5355,5360
// Used by the morning check & cash pickup email. Returns ONLY job number, route and crew first names.
// No customer info and no dollar amounts. The token itself is never stored here, only its hash.
import { createHash, timingSafeEqual } from "node:crypto";

const TOKEN_HASH = "38d113a462eb671f4c6eeb3c8fd174bd13e60280638f954aef9c44c05ad0f41e";
const json = (body, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "cache-control": "private, no-store", "x-robots-tag": "noindex, nofollow" },
  });
const isRoute = (e) => /\broute\b/i.test(`${e.first_name || ""} ${e.last_name || ""}`);

export default async (req) => {
  const q = new URL(req.url).searchParams;
  const got = createHash("sha256").update(q.get("k") || "").digest();
  if (!timingSafeEqual(got, Buffer.from(TOKEN_HASH, "hex"))) return json({ error: "not allowed" }, 401);
  const want = [...new Set((q.get("jobs") || "").split(",").map((s) => s.trim()).filter((s) => /^\d{1,7}(-\d{1,3})?$/.test(s)))].slice(0, 40);
  if (!want.length) return json({ error: "jobs required" }, 400);
  if (!process.env.HCP_API_KEY) return json({ error: "HCP_API_KEY is not set" }, 500);

  const found = {};
  try {
    // newest jobs first; stop as soon as every job number is found (at most 600 jobs back)
    for (let page = 1; page <= 6 && want.some((n) => !found[n]); page++) {
      const res = await fetch(`https://api.housecallpro.com/jobs?page=${page}&page_size=100&sort_by=created_at&sort_direction=desc`, {
        headers: { Authorization: "Token " + process.env.HCP_API_KEY, Accept: "application/json" },
      });
      if (!res.ok) throw new Error("HCP " + res.status);
      const jobs = (await res.json()).jobs || [];
      for (const j of jobs) {
        const n = String(j.invoice_number || "");
        if (!want.includes(n) || found[n]) continue;
        const team = j.assigned_employees || [];
        found[n] = {
          job: n,
          route: team.filter(isRoute).map((e) => `${e.first_name || ""} ${e.last_name || ""}`.trim()).join(" + ") || null,
          crew: team.filter((e) => !isRoute(e)).map((e) => String(e.first_name || "").trim()).filter(Boolean),
        };
      }
      if (jobs.length < 100) break;
    }
  } catch (e) {
    return json({ error: "Housecall Pro lookup failed" }, 502);
  }
  return json({ jobs: want.map((n) => found[n] || { job: n, route: null, crew: [], notFound: true }) });
};

export const config = { path: "/api/job-route" };
