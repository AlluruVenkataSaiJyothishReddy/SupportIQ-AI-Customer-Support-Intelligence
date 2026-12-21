export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export type Query = Record<string, string | number | boolean | undefined>;

interface Options {
  method?: string;
  body?: unknown;
  query?: Query;
}

/** Sends a request, and throws an ApiError unless the server accepted it. */
async function send(path: string, { method = "GET", body, query = {} }: Options): Promise<Response> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined) params.set(key, String(value));
  }
  const search = params.size ? `?${params}` : "";

  // The browser itself sets the content type of a form, because it includes a separator.
  const form = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}${search}`, {
      method,
      // The server refuses cookie-authenticated changes without this header.
      headers: { ...(!form && { "Content-Type": "application/json" }), "X-SupportIQ-Request": "1" },
      body: form ? body : body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Check that it is running, then try again.");
  }
  if (response.ok) return response;
  const data = await response.json().catch(() => null);
  throw new ApiError(
    response.status,
    data?.error?.message ?? `The server returned an error (${response.status}).`,
  );
}

export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const response = await send(path, options);
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

/** Saves a file from the server. Returns the response headers. */
export async function download(path: string, query: Query): Promise<Headers> {
  const response = await send(path, { query });
  const name = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") ?? "")?.[1];
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name ?? "download";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
  return response.headers;
}
