import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { DocumentPage } from "../src/pages/DocumentPage";

function stub(mimeType: string, body: string) {
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/api/documents/d1")) {
      return new Response(JSON.stringify({ sys_id: "d1", sys_title: "file", sys_primaryType: "SysFile", sysfile_blob: { mimeType } }));
    }
    if (url.endsWith("/api/documents/d1/content")) return new Response(body, { headers: { "Content-Type": mimeType } });
    if (url.endsWith("/api/documents/d1/embeddings")) {
      return new Response(JSON.stringify({ docId: "d1", count: 2, embeddings: [
        { id: "c1", text: "Partner onboarding checklist", dims: 1024, preview: [] },
        { id: "c2", text: "1. Countersign the partner agreement.", dims: 1024, preview: [] },
      ] }));
    }
    return new Response(JSON.stringify({ results: [] }));
  }));
}
afterEach(() => vi.unstubAllGlobals());

async function openContent() {
  const user = userEvent.setup();
  render(
    <MemoryRouter initialEntries={["/documents/d1"]}>
      <Routes><Route path="/documents/:docId" element={<DocumentPage />} /></Routes>
    </MemoryRouter>,
  );
  await user.click(await screen.findByRole("tab", { name: "Content" }));
  return screen.getByRole("region", { name: "Document content" });
}

describe("Content tab shows the document inline", () => {
  it("renders Markdown, including tables and strikethrough", async () => {
    stub("text/markdown", "# Q4 Pricing\n\n| Plan | Price |\n|---|---|\n| Team | €18,000 |\n\n~~old~~ new");
    const panel = await openContent();
    expect(await within(panel).findByRole("heading", { name: "Q4 Pricing" })).toBeInTheDocument();
    expect(within(panel).getByRole("cell", { name: "€18,000" })).toBeInTheDocument();
    expect(panel.querySelector("del")?.textContent).toBe("old");
    expect(within(panel).getByRole("link", { name: /Open original/ })).toHaveAttribute("href", "/api/documents/d1/content");
  });

  it("opens links inside a document in a new tab, so Studio stays put", async () => {
    stub("text/markdown", "See [the source](https://example.com/a).");
    const panel = await openContent();
    const link = await within(panel).findByRole("link", { name: "the source" });
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noreferrer");
  });

  it("never renders HTML from inside Markdown", async () => {
    stub("text/markdown", "hello <img src=x onerror=alert(1)>");
    const panel = await openContent();
    await within(panel).findByText(/hello/);
    expect(panel.querySelector("img")).toBeNull();
  });

  it("shows HTML pages in a sandbox with scripts disabled", async () => {
    stub("text/html", "<h1>FAQ</h1>");
    const panel = await openContent();
    const frame = within(panel).getByTitle("Document preview");
    expect(frame.getAttribute("sandbox")).toBe("");
    expect(frame).toHaveAttribute("src", "/api/documents/d1/content");
  });

  it("shows the extracted text for formats a browser cannot display", async () => {
    stub("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "PK...");
    const panel = await openContent();
    expect(await within(panel).findByText("Partner onboarding checklist")).toBeInTheDocument();
    expect(within(panel).getByText(/extracted/i)).toBeInTheDocument();
  });
});
