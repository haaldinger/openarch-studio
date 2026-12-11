import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { App } from "../src/app";
import { refineQuery } from "../src/hxql";

describe("refineQuery", () => {
  it("adds a WHERE clause before ORDER BY", () => {
    expect(refineQuery("SELECT * FROM SysFile ORDER BY sys_title", "sys_parentId = 'f1'")).toBe(
      "SELECT * FROM SysFile WHERE sys_parentId = 'f1' ORDER BY sys_title",
    );
  });

  it("ANDs onto an existing WHERE without changing its meaning", () => {
    expect(refineQuery("SELECT * FROM SysFile WHERE a = '1' OR b = '2';", "c = '3'")).toBe(
      "SELECT * FROM SysFile WHERE (a = '1' OR b = '2') AND c = '3'",
    );
  });

  it("keeps ORDER BY when refining an existing WHERE", () => {
    expect(refineQuery("select * from SysFile where a = '1' order by sys_title", "c = '3'")).toBe(
      "select * from SysFile where (a = '1') AND c = '3' order by sys_title",
    );
  });
});

const hits: string[] = [];
beforeEach(() => {
  hits.length = 0;
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    let payload: unknown = {};
    if (url === "/api/session") payload = { username: "sam", actingAs: null, demoAdmin: false };
    if (url === "/api/config") payload = { baselineMode: false, demoMode: false };
    if (url.includes("/api/documents")) payload = { parentId: "root", documents: [] };
    if (url === "/api/search") {
      hits.push(JSON.parse(String(init?.body)).query);
      payload = {
        mode: "hxql",
        results: [{ id: "d1", title: "q4-pricing.md", snippet: null, score: null }],
        provenance: { providedBy: "OpenArch", extendedBy: null, requestPath: "/api/query", embeddingType: null, rerank: null, tookMs: 5 },
      };
    }
    if (url === "/api/search/facets") {
      payload = {
        facets: [
          { id: "folder", label: "Folder", buckets: [{ label: "Sales", count: 2, condition: "sys_parentId = 'f1'" }] },
        ],
      };
    }
    return new Response(JSON.stringify(payload), { status: 200 });
  }));
});
afterEach(() => vi.unstubAllGlobals());

describe("Search facets", () => {
  it("shows counts for HXQL results and refines the query when one is clicked", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter initialEntries={["/search"]}><App /></MemoryRouter>);
    await waitFor(() => screen.getByRole("heading", { name: "Search", level: 1 }));
    await user.click(screen.getByRole("tab", { name: "HXQL" }));
    await user.type(screen.getByLabelText("Search query"), "SELECT * FROM SysFile ORDER BY sys_title");
    await user.click(screen.getByRole("button", { name: "Search" }));

    const chip = await screen.findByRole("button", { name: /Sales\s*2/ });
    await user.click(chip);

    await waitFor(() => expect(hits).toHaveLength(2));
    expect(hits[1]).toBe("SELECT * FROM SysFile WHERE sys_parentId = 'f1' ORDER BY sys_title");
    expect(screen.getByLabelText("Search query")).toHaveValue(hits[1]);
  });
});
