export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

type Query = Record<string, string | number | undefined>;

export async function api<T>(
  path: string,
  { method = "GET", body, query = {} }: { method?: string; body?: unknown; query?: Query } = {},
): Promise<T> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined) params.set(key, String(value));
  }
  const search = params.size ? `?${params}` : "";

  let response: Response;
  try {
    response = await fetch(`/api/v1${path}${search}`, {
      method,
      // The server refuses cookie-authenticated changes without this header.
      headers: { "Content-Type": "application/json", "X-SupportIQ-Request": "1" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Check that it is running, then try again.");
  }
  if (response.status === 204) return undefined as T;

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(
      response.status,
      data?.error?.message ?? `The server returned an error (${response.status}).`,
    );
  }
  return data as T;
}
