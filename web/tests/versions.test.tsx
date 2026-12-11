import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { DocumentPage } from "../src/pages/DocumentPage";

const DOC = { sys_id: "d1", sys_title: "Policy.md", sys_primaryType: "SysFile", sys_mixinTypes: [] };
let versions: { id: string; label: string; title: string; created: string; createdBy: string | null }[] = [];
const calls: { url: string; method: string; body: unknown }[] = [];

beforeEach(() => {
  calls.length = 0;
  versions = [{ id: "v1", label: "1.0", title: "Policy.md", created: "2026-12-11T01:35:00Z", createdBy: "admin" }];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    if (method !== "GET") calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
    let payload: unknown = { results: [] };
    let status = 200;
    if (url.endsWith("/api/documents/d1")) payload = DOC;
    if (url.endsWith("/api/documents/d1/versions") && method === "GET") payload = { versions };
    if (url.endsWith("/api/documents/d1/versions") && method === "POST") {
      versions = [{ id: "v2", label: "2.0", title: "Policy.md", created: "2026-12-11T02:00:00Z", createdBy: "admin" }, ...versions];
      payload = { version: versions[0] };
      status = 201;
    }
    if (url.endsWith("/versions/v1/restore")) payload = { ok: true, docId: "d1", versionId: "v1", jobId: "j1" };
    if (url.endsWith("/api/documents/d1/copy")) {
      payload = { document: { id: "c1", title: "Policy copy" } };
      status = 201;
    }
    return new Response(JSON.stringify(payload), { status });
  }));
});
afterEach(() => vi.unstubAllGlobals());

function renderDoc() {
  render(
    <MemoryRouter initialEntries={["/documents/d1"]}>
      <Routes>
        <Route path="/documents/:docId" element={<DocumentPage />} />
        <Route path="/documents" element={<p>documents index</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("Document versions", () => {
  it("lists versions, saves a new one, and restores an earlier one", async () => {
    const user = userEvent.setup();
    renderDoc();
    await user.click(await screen.findByRole("tab", { name: "Versions" }));
    const list = await screen.findByRole("list", { name: "Versions" });
    expect(within(list).getByText("1.0")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Save version" }));
    await waitFor(() => expect(within(screen.getByRole("list", { name: "Versions" })).getByText("2.0")).toBeInTheDocument());
    expect(calls.find((c) => c.url.endsWith("/versions"))?.body).toEqual({ minor: false });

    const first = within(screen.getByRole("list", { name: "Versions" })).getAllByRole("listitem")[1];
    await user.click(within(first).getByRole("button", { name: "Restore" }));
    await user.click(await screen.findByRole("button", { name: "Restore this version" }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/versions/v1/restore"))).toBe(true));
    expect(await screen.findByRole("status")).toHaveTextContent(/Re-indexing for search/);
  });
});

describe("Copy document", () => {
  it("copies into a chosen folder under a new name and opens the copy", async () => {
    const user = userEvent.setup();
    renderDoc();
    await user.click(await screen.findByRole("button", { name: /Copy/ }));
    const name = await screen.findByLabelText("Name of the copy");
    expect(name).toHaveValue("Copy of Policy.md");
    await user.clear(name);
    await user.type(name, "Policy copy");
    await user.click(screen.getByRole("button", { name: "Copy here" }));
    await waitFor(() => expect(calls.find((c) => c.url.endsWith("/copy"))?.body).toEqual({
      targetParentId: "00000000-0000-0000-0000-000000000000",
      name: "Policy copy",
    }));
  });
});

describe("Version notices belong to one document", () => {
  it("clears the re-index notice when you move to another document", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/documents/d1"]}>
        <Routes>
          <Route path="/documents/:docId" element={<DocumentPage />} />
        </Routes>
      </MemoryRouter>,
    );
    await user.click(await screen.findByRole("tab", { name: "Versions" }));
    await user.click(await screen.findByRole("button", { name: "Restore" }));
    await user.click(await screen.findByRole("button", { name: "Restore this version" }));
    expect(await screen.findByRole("status")).toHaveTextContent(/Re-indexing/);

    await user.click(screen.getByRole("button", { name: /Copy/ }));
    await user.click(await screen.findByRole("button", { name: "Copy here" }));
    await waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
  });
});
