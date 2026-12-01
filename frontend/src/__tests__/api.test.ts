import { afterEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, post } from "@/lib/api";

function mockFetch(impl: (url?: string, init?: RequestInit) => Promise<Response>) {
  const fn = vi.fn(impl);
  vi.stubGlobal("fetch", fn);
  return fn;
}

afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("prefixes /api and returns parsed JSON", async () => {
    const fn = mockFetch(async () => new Response(JSON.stringify({ ok: 1 }), { status: 200 }));
    await expect(api("/health")).resolves.toEqual({ ok: 1 });
    expect(fn).toHaveBeenCalledWith("/api/health", expect.objectContaining({ cache: "no-store" }));
  });

  it("surfaces FastAPI string details", async () => {
    mockFetch(async () => new Response(JSON.stringify({ detail: "file exceeds 10 MB limit" }), { status: 413 }));
    await expect(api("/uploads")).rejects.toMatchObject({ status: 413, message: "file exceeds 10 MB limit" });
  });

  it("joins FastAPI validation error arrays", async () => {
    mockFetch(async () =>
      new Response(JSON.stringify({ detail: [{ msg: "field required" }, { msg: "bad type" }] }), { status: 422 }),
    );
    await expect(post("/accounts", {})).rejects.toThrow("field required; bad type");
  });

  it("reports network failures clearly", async () => {
    mockFetch(async () => {
      throw new TypeError("Failed to fetch");
    });
    const err = (await api("/dashboard").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(0);
    expect(err.message).toMatch(/Cannot reach/);
  });

  it("does not force a JSON content type on multipart uploads", async () => {
    const fn = mockFetch(async () => new Response("{}", { status: 200 }));
    const form = new FormData();
    await api("/uploads", { method: "POST", body: form });
    const init = fn.mock.calls[0][1] as RequestInit;
    expect(init.headers).toBeUndefined();
  });
});
