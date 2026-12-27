import { errorText } from "./en";

let token = sessionStorage.getItem("rcip_token") || "";
let refreshToken = sessionStorage.getItem("rcip_refresh") || "";
export const setToken = (t: string, r?: string) => {
  token = t; t ? sessionStorage.setItem("rcip_token", t) : sessionStorage.removeItem("rcip_token");
  if (!t) { refreshToken = ""; sessionStorage.removeItem("rcip_refresh"); }
  else if (r) { refreshToken = r; sessionStorage.setItem("rcip_refresh", r); }
};
export const hasToken = () => !!token;

// offending = detail tambahan dari server (mis. dokumen yang sudah ada saat DUPLICATE_SUSPECTED)
export class ApiError extends Error {
  constructor(public code: string, message: string, public status: number, public offending?: any) { super(message); }
}

/** Sesi berakhir: hapus token lalu beri tahu App agar kembali ke halaman masuk. */
function endSession() { setToken(""); sessionStorage.removeItem("rcip_me"); window.dispatchEvent(new Event("rcip:session-ended")); }

// Token akses berumur pendek (30 menit). Token penyegar hanya sekali pakai, jadi permintaan yang gagal bersamaan
// harus menunggu SATU penyegaran yang sama; memakai token penyegar dua kali akan mencabut sesinya.
let refreshing: Promise<boolean> | null = null;
function renew(): Promise<boolean> {
  refreshing ??= fetch("/api/v1/auth/refresh", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: refreshToken }) })
    .then(async r => { if (!r.ok) return false; const d = (await r.json()).data; setToken(d.access_token, d.refresh_token); return true; })
    .catch(() => false).finally(() => { refreshing = null; });
  return refreshing;
}

/** fetch bertoken: bila token kedaluwarsa, segarkan sekali lalu ulangi permintaannya. */
async function authFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const used = token;
  const call = () => fetch(`/api/v1${path}`, { ...init, headers: { ...(init.headers as Record<string, string>), ...(token ? { Authorization: `Bearer ${token}` } : {}) } });
  const res = await call().catch(() => { throw new ApiError("OFFLINE", "Cannot reach the server. Check your connection, then try again.", 0); });
  if (res.status !== 401 || !used) return res;
  if (used !== token || (refreshToken && await renew())) return call();
  endSession();
  return res;
}

/** Keluar: cabut sesi di server lebih dulu, lalu hapus token di peramban. */
export async function logout() {
  try { await authFetch("/auth/logout", { method: "POST" }); } catch { /* server tidak terjangkau: tetap keluar di peramban */ }
  setToken(""); sessionStorage.removeItem("rcip_me");
}

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; form?: FormData } = {}): Promise<T> {
  const headers: Record<string, string> = {};
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.body); }
  const res = await authFetch(path, { method: opts.method || (body ? "POST" : "GET"), headers, body });
  const json = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(json.detail) ? json.detail.map((d: any) => `${d.loc?.slice(-1)[0]}: ${d.msg}`).join("; ") : json.detail;
    const code = json.error_code || String(res.status);
    throw new ApiError(code, errorText(code, json.message || detail || (res.status >= 500 ? "The server is not responding. Try again in a moment." : "The request failed. Try again.")), res.status, json.offending);
  }
  return json.data as T;
}

/** Unduh berkas biner (bukti, ekspor CSV) dengan token. */
export async function download(path: string, filename: string) {
  const res = await authFetch(path);
  if (!res.ok) { const j = await res.json().catch(() => ({})); throw new ApiError(j.error_code || String(res.status), errorText(j.error_code, j.message || "The download failed. Try again."), res.status); }
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a"); a.href = url; a.download = filename; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Buka berkas (mis. PDF asli versi regulasi) di tab baru dengan token.
 *  Tab dibuka lebih dulu (sinkron, saat klik) agar tidak diblokir pemblokir pop-up, lalu diisi setelah berkas terunduh. */
export async function openFile(path: string) {
  const tab = window.open("", "_blank");
  try {
    const res = await authFetch(path);
    if (!res.ok) { const j = await res.json().catch(() => ({})); throw new ApiError(j.error_code || String(res.status), errorText(j.error_code, j.message || "The file could not be opened."), res.status); }
    const url = URL.createObjectURL(await res.blob());
    if (tab) tab.location.href = url; else window.open(url, "_blank");
    setTimeout(() => URL.revokeObjectURL(url), 60000);  // beri waktu tab memuat berkas
  } catch (e) { tab?.close(); throw e; }
}
