import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BrowserCaptureSettings } from "../components/browser-capture-settings";
import { api } from "../lib/api";
import { useData } from "../lib/use-data";

vi.mock("../lib/api", () => ({ api: vi.fn() }));
vi.mock("../lib/use-data", () => ({ useData: vi.fn() }));

const apiMock = vi.mocked(api);
const useDataMock = vi.mocked(useData);
const reload = vi.fn(async () => undefined);

beforeEach(() => {
  vi.clearAllMocks();
  useDataMock.mockImplementation((path: string) => ({
    data: path.includes("/devices") ? [] : [],
    loading: false,
    error: "",
    reload,
  }));
});

afterEach(cleanup);

describe("browser capture settings", () => {
  it("shows local install instructions and generates a one-time pairing code", async () => {
    apiMock.mockResolvedValue({
      pairing_code: "ABCD-EFGH",
      expires_at: "2026-07-23T12:10:00Z",
      expires_in: 600,
    });
    render(<BrowserCaptureSettings />);

    expect(screen.getByText(/chrome:\/\/extensions/)).toBeInTheDocument();
    expect(screen.getByText(/browser-extension\/dist/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /生成 10 分钟配对码/ }));

    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/browser-observations/pairing-codes",
        { method: "POST", body: "{}" },
      ),
    );
    expect(await screen.findByText("ABCD-EFGH")).toBeInTheDocument();
  });
});
