export type Settings = Record<string, string>;
export interface Status {
  remote?: Remote | null;
  name: string;
  source: string;
  connected: boolean;
  settings: Settings;
  choices: Record<string, string[]>;
  elapsed: number;
  recording: string | null;
  busy: boolean;
  error: string;
  fps: number;
  battery: number;
  free: number;
  canRecord: boolean;
}
export const root = "/api/v1/";
export async function call<T>(
  path: string,
  method = "GET",
  body?: Settings,
): Promise<T> {
  const response = await fetch(root + path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(20000),
  });
  if (!response.ok)
    throw Error((await response.json()).detail || "Request failed");
  return response.json();
}
export function subscribe(receive: (s: Status | null) => void) {
  let closed = false,
    timer: number;
  let ws: WebSocket;
  function open() {
    ws = new WebSocket(
      (location.protocol === "https:" ? "wss://" : "ws://") +
        location.host +
        root +
        "ws",
    );
    ws.onmessage = (e) => receive(JSON.parse(e.data));
    ws.onclose = () => {
      if (!closed) {
        receive(null);
        timer = window.setTimeout(open, 1500);
      }
    };
  }
  open();
  return () => {
    closed = true;
    clearTimeout(timer);
    ws.close();
  };
}
export interface Remote {
  mode: "wifi" | "card" | "ble" | "offline";
  wifi: boolean;
  card: boolean;
  ble: boolean;
  busy: boolean;
  error: string;
  previewError: string;
  device: { model?: string; version?: string; controls?: number[] };
  fields: {
    Code: number;
    Name: string;
    Group: string;
    Raw: string;
    Display: string;
    Values: Record<string, string>;
  }[];
}
export async function wireless(
  op: string,
  body?: Record<string, number>,
): Promise<Remote> {
  const res = await fetch(root + "remote/" + op, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw Error(data.detail);
  return data;
}
