import { failureMessage } from "./http";

/** Deletes every stored record (the server requires the confirmation word). */
export async function resetDemo(): Promise<{ total: number; removed: Record<string, number> }> {
  const response = await fetch("/api/demo/reset", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ confirm: "RESET" }),
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body?.detail?.message ?? failureMessage(response.status));
  return body;
}
