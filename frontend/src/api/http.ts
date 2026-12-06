// What to tell the user when a request fails without a message from the API (Phase 12). The dev server's proxy
// answers 502 while the API is down, so a bare status code would say nothing useful.
export function failureMessage(status: number): string {
  if (status === 502 || status === 503 || status === 504) {
    return "Could not reach the API. Check that it is running, then try again.";
  }
  if (status >= 500) return `The API hit an unexpected error (HTTP ${status}). Try again; if it keeps happening, check the API log.`;
  return `Request failed (HTTP ${status}).`;
}
