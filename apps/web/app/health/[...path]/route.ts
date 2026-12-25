import { proxyToApi } from "@/lib/proxy";

export const GET = (request: Request) => proxyToApi(request);
