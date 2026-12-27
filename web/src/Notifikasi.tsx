import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { noticeText } from "./en";
import { Icon, fmtTime } from "./ui";

type Item = { id: string; kind: string; title: string; body: string | null; link: string | null; created_at: string; read_at: string | null };

/** Tasks, deadlines, escalations, and approvals addressed to this user. Refreshed every minute. */
export function Notifikasi({ go }: { go: (route: string) => void }) {
  const [data, setData] = useState<{ unread: number; items: Item[] }>({ unread: 0, items: [] }), [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const load = useCallback(() => { api("/notifications?limit=30").then(setData).catch(() => undefined); }, []);
  useEffect(() => { load(); const t = setInterval(load, 60000); return () => clearInterval(t); }, [load]);
  useEffect(() => {
    const close = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); }, esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("click", close); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("click", close); document.removeEventListener("keydown", esc); };
  }, []);
  const read = (id?: string) => api(`/notifications/read${id ? `?notification_id=${id}` : ""}`, { method: "POST" }).then(load).catch(() => undefined);
  const openItem = (n: Item) => { setOpen(false); if (!n.read_at) read(n.id); if (n.link) go(n.link); };
  return <div className="notif" ref={box}>
    <button className="btn" aria-expanded={open} onClick={() => { if (!open) load(); setOpen(!open); }}><Icon n="bell" />Notifications{data.unread > 0 && <b className="count">{data.unread > 99 ? "99+" : data.unread}</b>}</button>
    {open && <div className="notif-panel" role="dialog" aria-label="Notifications"><div className="between"><h2>Notifications</h2>{data.unread > 0 && <button className="link" onClick={() => read()}>Mark all as read</button>}</div>
      {data.items.length ? data.items.map(n => <button key={n.id} className="item" onClick={() => openItem(n)}>{n.read_at ? noticeText(n.kind, n.title) : <b>{noticeText(n.kind, n.title)}</b>}<div className="small muted">{fmtTime(n.created_at)}{!n.read_at && ", unread"}</div></button>) : <p className="muted">You have no notifications.</p>}</div>}
  </div>;
}
