import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { App } from "../src/app";

let unavailable = false;
let demoAdmin = false;
const posted: { url: string; body: Record<string, unknown> }[] = [];
beforeEach(() => {
  unavailable = false;
  demoAdmin = false;
  posted.length = 0;
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (init?.method === "POST" && init.body) posted.push({ url, body: JSON.parse(String(init.body)) });
    let payload: unknown = {};
    let status = 200;
    if (url === "/api/session") payload = { username: "fiona", actingAs: null, demoAdmin };
    if (url === "/api/config") payload = { baselineMode: false, demoMode: demoAdmin };
    if (url === "/api/demo/personas") payload = [];
    if (url === "/api/demo/comicverse/available") payload = { available: true };
    if (url.includes("/api/documents")) payload = { parentId: "root", documents: [] };
    if (url === "/api/mcp/connection") {
      status = unavailable ? 503 : 200;
      payload = unavailable ? { detail: "OpenArch connection check failed" } : {
        status: "connected", caller: "fiona", server: "openarch", version: "0.15.0", transport: "stdio",
        tools: [{ name: "query", enabled: true, description: "Run a query", schema: {
          type: "object", properties: { query: { type: "string" }, limit: { type: "integer", default: 25 } }, required: ["query"],
        } }, { name: "clean", enabled: false, schema: null }],
      };
    }
    if (url === "/api/mcp/run") payload = {
      caller: "fiona", tool: "query", arguments: { query: "SELECT * FROM SysFile", limit: 25 },
      outcome: "success", data: { documents: [{ sys_id: "11111111-1111-1111-1111-111111111111", sys_title: "Comicverse fixture" }] },
      text: "", documentIds: ["11111111-1111-1111-1111-111111111111"], durationMs: 25, truncated: false,
    };
    if (url === "/api/mcp/compare") payload = {
      complete: true, onlyLeft: ["11111111-1111-1111-1111-111111111111"], onlyRight: [], both: [],
      results: ["fiona", "erin"].map((caller) => ({ caller, tool: "query", arguments: {}, outcome: "success", data: { documents: [] }, text: "", documentIds: [], durationMs: 25, truncated: false })),
    };
    return new Response(JSON.stringify(payload), { status });
  }));
});
afterEach(() => vi.unstubAllGlobals());

function renderAgents() {
  render(<MemoryRouter initialEntries={["/agents"]}><App /></MemoryRouter>);
}

describe("Studio MCP Agents", () => {
  it("makes Comicverse setup available in the demo-admin menu", async () => {
    demoAdmin = true;
    const user = userEvent.setup();
    renderAgents();
    await waitFor(() => screen.getByRole("heading", { name: "Agents", level: 1 }));
    await user.click(screen.getByRole("button", { name: /^Demo/ }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Set up Comicverse" })).toBeEnabled());
  });

  it("labels bounded comparison counts as page differences", async () => {
    demoAdmin = true;
    const user = userEvent.setup();
    renderAgents();
    await waitFor(() => screen.getByRole("heading", { name: "Agents", level: 1 }));
    await user.click(screen.getByRole("button", { name: /check connection/i }));
    await waitFor(() => screen.getByText("Connected"));
    await user.click(screen.getByRole("tab", { name: "Playground" }));
    await user.click(screen.getByLabelText("Compare personas"));
    await user.click(screen.getByRole("button", { name: /^run$/i }));
    await waitFor(() => expect(screen.getByText("Left page only: 1")).toBeInTheDocument());
  });
  it("exposes Agents and only connects after a successful check", async () => {
    const user = userEvent.setup();
    renderAgents();
    await waitFor(() => expect(screen.getByRole("heading", { name: "Agents", level: 1 })).toBeInTheDocument());
    expect(screen.getByText("Not checked")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /check connection/i }));
    await waitFor(() => expect(screen.getByText("Connected")).toBeInTheDocument());
    expect(screen.getByText("clean")).toBeInTheDocument();
  });

  it("runs a discovered tool and links actual returned document IDs", async () => {
    const user = userEvent.setup();
    renderAgents();
    await waitFor(() => screen.getByRole("heading", { name: "Agents", level: 1 }));
    await user.click(screen.getByRole("button", { name: /check connection/i }));
    await waitFor(() => screen.getByText("Connected"));
    await user.click(screen.getByRole("tab", { name: "Playground" }));
    await user.click(screen.getByRole("button", { name: /^run$/i }));
    await waitFor(() => expect(screen.getByRole("link", { name: /open document/i })).toHaveAttribute("href", "/documents/11111111-1111-1111-1111-111111111111"));
    expect(screen.getByText(/Comicverse fixture/)).toBeInTheDocument();
    expect(screen.queryByText(/"documents"\s*:/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "JSON" }));
    expect(screen.getByText("sys_title", { exact: true })).not.toBeVisible();
    await user.click(screen.getByRole("button", { name: "Expand all" }));
    expect(screen.getByText("sys_title", { exact: true })).toBeVisible();
    await user.type(screen.getByRole("searchbox", { name: "Search JSON" }), "no-such-field");
    expect(screen.getByText("No matches")).toBeVisible();
    await user.clear(screen.getByRole("searchbox", { name: "Search JSON" }));
    await user.type(screen.getByRole("searchbox", { name: "Search JSON" }), "documents");
    expect(screen.getByText("sys_title", { exact: true })).toBeVisible();
  });

  it("runs a ready-made scenario in one click, connecting first if needed", async () => {
    demoAdmin = true;
    const user = userEvent.setup();
    renderAgents();
    await waitFor(() => screen.getByRole("heading", { name: "Agents", level: 1 }));
    await user.click(screen.getByRole("tab", { name: "Playground" }));
    await user.click(screen.getByRole("button", { name: /Who can find the contract\?/ }));

    await waitFor(() => expect(posted.some((p) => p.url === "/api/mcp/compare")).toBe(true));
    const compare = posted.find((p) => p.url === "/api/mcp/compare")!.body;
    expect(compare.personas).toEqual(["henry", "fiona"]);
    expect(compare.tool).toBe("query");
    expect(String((compare.arguments as { query: string }).query)).toContain("northwind-contoso-msa.md");
    expect(await screen.findByText("Left page only: 1")).toBeInTheDocument();
  });

  it("offers only single-identity scenarios to people who cannot compare personas", async () => {
    const user = userEvent.setup();
    renderAgents();
    await waitFor(() => screen.getByRole("heading", { name: "Agents", level: 1 }));
    await user.click(screen.getByRole("tab", { name: "Playground" }));
    expect(screen.getByRole("button", { name: /Who is the agent\?/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Who can find the contract\?/ })).not.toBeInTheDocument();
  });

  it("does not report Connected when the backend check fails", async () => {
    unavailable = true;
    const user = userEvent.setup();
    renderAgents();
    await waitFor(() => screen.getByRole("heading", { name: "Agents", level: 1 }));
    await user.click(screen.getByRole("button", { name: /check connection/i }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("OpenArch connection check failed"));
    expect(screen.queryByText("Connected")).not.toBeInTheDocument();
  });
});