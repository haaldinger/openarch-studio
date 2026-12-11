import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, uploadDocument } from "../src/api";

class FakeXHR {
  static last: FakeXHR;
  upload: { onprogress: ((e: { lengthComputable: boolean; loaded: number; total: number }) => void) | null } = { onprogress: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  status = 200;
  statusText = "OK";
  responseText = JSON.stringify({ sys_id: "d1", sys_title: "big.pdf" });
  withCredentials = false;
  method = "";
  url = "";
  constructor() { FakeXHR.last = this; }
  open(method: string, url: string) { this.method = method; this.url = url; }
  send() {
    this.upload.onprogress?.({ lengthComputable: true, loaded: 25, total: 100 });
    this.upload.onprogress?.({ lengthComputable: true, loaded: 100, total: 100 });
    this.onload?.();
  }
}

afterEach(() => vi.unstubAllGlobals());

describe("uploadDocument progress", () => {
  it("reports progress for large files and resolves with the stored document", async () => {
    vi.stubGlobal("XMLHttpRequest", FakeXHR);
    const seen: number[] = [];
    const big = new File([new Uint8Array(2 * 1024 * 1024)], "big.pdf");

    const doc = await uploadDocument(big, "folder-1", undefined, (fraction) => seen.push(fraction));

    expect(seen).toEqual([0.25, 1]);
    expect(doc.sys_title).toBe("big.pdf");
    expect(FakeXHR.last.method).toBe("POST");
    expect(FakeXHR.last.url).toBe("/api/documents?parentId=folder-1");
    expect(FakeXHR.last.withCredentials).toBe(true);
  });

  it("turns a failed upload into an ApiError with the server's detail", async () => {
    class Rejecting extends FakeXHR {
      status = 413;
      statusText = "Payload Too Large";
      responseText = JSON.stringify({ detail: "File too large" });
    }
    vi.stubGlobal("XMLHttpRequest", Rejecting);
    const big = new File([new Uint8Array(2 * 1024 * 1024)], "big.pdf");
    await expect(uploadDocument(big, undefined, undefined, () => undefined)).rejects.toMatchObject({
      status: 413,
      message: "File too large",
    });
    expect(ApiError).toBeDefined();
  });

  it("keeps small files on plain fetch even when progress is requested", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ sys_id: "d2" }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("XMLHttpRequest", class { constructor() { throw new Error("XHR should not be used"); } });
    await uploadDocument(new File(["hi"], "small.txt"), undefined, undefined, () => undefined);
    expect(fetchMock).toHaveBeenCalledOnce();
  });
});
