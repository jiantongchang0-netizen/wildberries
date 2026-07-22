import { render, screen } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { describe, expect, it, vi } from "vitest";
import { DataBadge, EmptyState, ErrorState, LoadingState } from "../components/ui";

describe("data states and provenance badges", () => {
  it("renders every provenance distinction", () => {
    render(<><DataBadge type="official"/><DataBadge type="public"/><DataBadge type="estimate"/><DataBadge type="demo"/><DataBadge type="missing"/></>);
    expect(screen.getByText("官方 API 数据")).toBeInTheDocument();
    expect(screen.getByText("公开观察数据")).toBeInTheDocument();
    expect(screen.getByText("估算")).toBeInTheDocument();
    expect(screen.getByText("演示数据")).toBeInTheDocument();
    expect(screen.getByText("无数据")).toBeInTheDocument();
  });

  it("renders loading, empty and retryable error states", () => {
    const retry = vi.fn();
    const { rerender } = render(<LoadingState/>);
    expect(screen.getByText("正在读取数据")).toBeInTheDocument();
    rerender(<EmptyState/>);
    expect(screen.getByText("暂无数据")).toBeInTheDocument();
    rerender(<ErrorState message="连接失败" retry={retry}/>);
    screen.getByRole("button", { name: "重新加载" }).click();
    expect(retry).toHaveBeenCalledOnce();
  });
});
