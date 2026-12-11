import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { App } from "../src/app";

let vocabularies: { id: string }[] = [];
let vocabStatus = 200;
const calls: { url: string; method: string; body: unknown }[] = [];

beforeEach(() => {
  calls.length = 0;
  vocabularies = [{ id: "regions" }];
  vocabStatus = 200;
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    if (method !== "GET") calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
    let payload: unknown = {};
    let status = 200;
    if (url === "/api/session") payload = { username: "admin", actingAs: null, demoAdmin: false };
    if (url === "/api/config") payload = { baselineMode: false, demoMode: false };
    if (url === "/api/admin/model") {
      payload = {
        version: 3,
        types: [
          { name: "SysContent", extends: null, mixins: [], fields: [{ name: "sys_title", type: "string" }] },
          { name: "SysFile", extends: "SysContent", mixins: ["SysFilish"], fields: [{ name: "sys_title", type: "string" }, { name: "sysfile_blob", type: "blob" }] },
        ],
        mixins: [{ name: "SysFilish", schemas: ["sysfile"] }],
      };
    }
    if (url === "/api/admin/policies") payload = { version: 1, policies: [] };
    if (url === "/api/admin/vocabularies" && method === "GET") {
      status = vocabStatus;
      payload = vocabStatus === 200 ? { vocabularies } : { detail: "Not permitted" };
    }
    if (url === "/api/admin/vocabularies" && method === "POST") {
      vocabularies = [...vocabularies, { id: (JSON.parse(String(init?.body)) as { id: string }).id }];
      payload = { id: "x" };
      status = 201;
    }
    if (url === "/api/admin/vocabularies/regions") payload = { entries: [{ key: "emea", label: "EMEA" }] };
    return new Response(JSON.stringify(payload), { status });
  }));
});
afterEach(() => vi.unstubAllGlobals());

function renderAdmin() {
  render(<MemoryRouter initialEntries={["/admin"]}><App /></MemoryRouter>);
}

describe("Admin", () => {
  it("shows the content model and the fields a type inherits", async () => {
    const user = userEvent.setup();
    renderAdmin();
    await waitFor(() => screen.getByRole("heading", { name: "Admin", level: 1 }));
    const row = (await screen.findByText("SysFile")).closest("button")!;
    expect(within(row).getByText(/extends SysContent/)).toBeInTheDocument();
    await user.click(row);
    expect(await screen.findByText("sysfile_blob")).toBeInTheDocument();
  });

  it("creates a vocabulary and lists its entries", async () => {
    const user = userEvent.setup();
    renderAdmin();
    await user.click(await screen.findByRole("tab", { name: "Vocabularies" }));
    await user.click(await screen.findByRole("button", { name: "regions" }));
    expect(await screen.findByText("EMEA")).toBeInTheDocument();

    await user.type(screen.getByLabelText("New vocabulary id"), "teams");
    await user.click(screen.getByRole("button", { name: "Create vocabulary" }));
    await waitFor(() => expect(calls.find((c) => c.url === "/api/admin/vocabularies")?.body).toMatchObject({ id: "teams" }));
    expect(await screen.findByRole("button", { name: "teams" })).toBeInTheDocument();
  });

  it("explains when vocabularies need administrator rights", async () => {
    vocabStatus = 403;
    const user = userEvent.setup();
    renderAdmin();
    await user.click(await screen.findByRole("tab", { name: "Vocabularies" }));
    expect(await screen.findByText(/need administrator rights/i)).toBeInTheDocument();
  });
});
