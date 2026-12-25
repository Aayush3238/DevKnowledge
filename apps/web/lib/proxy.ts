/**
 * Runtime reverse proxy to the FastAPI service.
 *
 * Reading API_UPSTREAM per request (instead of at build time) lets the same image run
 * in Docker Compose (API_UPSTREAM=http://api:8000), locally (127.0.0.1:8000), or on
 * Render (API_UPSTREAM=https://<api-service>.onrender.com) with first-party cookies.
 */
export async function proxyToApi(request: Request): Promise<Response> {
  const upstream = process.env.API_UPSTREAM ?? "http://127.0.0.1:8000";
  const incoming = new URL(request.url);
  const target = new URL(incoming.pathname + incoming.search, upstream);

  const headers = new Headers(request.headers);
  headers.delete("host");

  const hasBody = !["GET", "HEAD"].includes(request.method);
  const body = hasBody ? await request.arrayBuffer() : undefined;

  let upstreamResponse: Response;
  try {
    upstreamResponse = await fetch(target, {
      method: request.method,
      headers,
      body,
      redirect: "manual",
      cache: "no-store",
    });
  } catch {
    return Response.json(
      { error: { code: "UPSTREAM_UNAVAILABLE", message: "API service is unavailable." } },
      { status: 503 },
    );
  }

  const responseHeaders = new Headers(upstreamResponse.headers);
  responseHeaders.delete("transfer-encoding");
  responseHeaders.delete("content-encoding");
  responseHeaders.delete("content-length");
  return new Response(upstreamResponse.body, {
    status: upstreamResponse.status,
    headers: responseHeaders,
  });
}
