import { proxyToApi } from "@/lib/proxy";

export const POST = (request: Request) => proxyToApi(request);
