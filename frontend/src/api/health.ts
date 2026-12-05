export interface HealthResponse {
  status: "ok" | "degraded";
  version: string;
  database: { reachable: boolean; schema_version: number | null; error: string | null };
  provider: { configured: boolean; provider: string | null; model: string | null };
}

/** Fetches /api/health. Throws on network failure or a non-2xx response. */
export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch("/api/health", { signal, headers: { Accept: "application/json" } });
  if (!response.ok) {
    throw new Error(`Health check failed with HTTP ${response.status}`);
  }
  return (await response.json()) as HealthResponse;
}
