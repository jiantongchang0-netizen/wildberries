import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CompetitorMonitorCard } from "../components/competitor-monitor-card";
import { api } from "../lib/api";
import { useData } from "../lib/use-data";
import type {
  CollectionJob,
  CompetitorCollectionStatus,
  CompetitorMonitoringConfig,
  Product,
} from "../types";

vi.mock("../lib/api", () => ({ api: vi.fn() }));
vi.mock("../lib/use-data", () => ({ useData: vi.fn() }));

const reload = vi.fn(async () => undefined);
const apiMock = vi.mocked(api);
const useDataMock = vi.mocked(useData);

const product: Product = {
  id: 7,
  nm_id: 123456,
  wb_url: "https://www.wildberries.ru/catalog/123456/detail.aspx",
  vendor_code: null,
  title: "竞品测试商品",
  brand: "Test Brand",
  seller_name: "Public Seller",
  ownership_type: "competitor",
  current_price: null,
  original_price: null,
  discount_percent: null,
  rating: null,
  review_count: null,
  image_url: null,
  created_at: "2026-07-21T00:00:00Z",
  updated_at: "2026-07-21T00:00:00Z",
};

const config: CompetitorMonitoringConfig = {
  id: 3,
  product_id: product.id,
  enabled: true,
  region: "Москва",
  keywords: ["кофе"],
  collection_frequency: "daily",
  max_search_pages: 2,
  collect_product_page: true,
  collect_search_position: true,
  save_evidence: false,
  last_collected_at: null,
  next_collection_at: "2026-07-22T12:00:00Z",
  consecutive_failures: 0,
  auto_paused: false,
  created_at: "2026-07-21T00:00:00Z",
  updated_at: "2026-07-21T00:00:00Z",
};

const successfulJob: CollectionJob = {
  id: 41,
  product_id: product.id,
  job_type: "manual",
  status: "success",
  created_at: "2026-07-22T01:00:00Z",
  started_at: "2026-07-22T01:00:01Z",
  finished_at: "2026-07-22T01:00:02Z",
  attempts: 1,
  error_code: null,
  error_message: null,
  collector_version: "fixture-v2",
  selector_version: "fixture-v2",
  records_created: 2,
  records_updated: 0,
  evidence_path: "runtime/competitor-evidence/job-41.json",
  duration_ms: 120,
};

function makeStatus(overrides: Partial<CompetitorCollectionStatus> = {}): CompetitorCollectionStatus {
  return {
    product,
    public_collection_enabled: true,
    config,
    latest_job: null,
    activity: {
      product_id: product.id,
      score: null,
      confidence: "low",
      sample_count: 2,
      distinct_timepoints: 1,
      first_observed_at: "2026-07-22T01:00:00Z",
      last_observed_at: "2026-07-22T01:00:00Z",
      formula: "documented formula",
      disclaimer: "公开页面推导值，不是官方广告数据。",
      explanation: "样本不足，至少需要 3 次有效公开观察，并覆盖 2 个不同时间点。",
    },
    snapshots: [],
    rankings: [],
    collected_field_count: 0,
    ...overrides,
  };
}

function renderStatus(status: CompetitorCollectionStatus) {
  useDataMock.mockReturnValue({ data: status, loading: false, error: "", reload });
  return render(<CompetitorMonitorCard product={product} />);
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("competitor public collection UI", () => {
  it("keeps collection disabled while the global public collector switch is off", () => {
    renderStatus(makeStatus({ public_collection_enabled: false }));

    expect(screen.getByText("公开采集未启用")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "立即采集" })).toBeDisabled();
  });

  it("saves normalized monitoring settings", async () => {
    const saved = { ...config, region: "Санкт-Петербург", keywords: ["кофе", "чай"] };
    apiMock.mockResolvedValue(saved);
    renderStatus(makeStatus());

    fireEvent.change(screen.getByLabelText("地区"), { target: { value: "Санкт-Петербург" } });
    fireEvent.change(screen.getByLabelText("关键词"), { target: { value: "кофе\nчай" } });
    fireEvent.click(screen.getByRole("button", { name: "保存设置" }));

    await waitFor(() => expect(apiMock).toHaveBeenCalledWith(
      `/competitors/${product.id}/monitoring-config`,
      expect.objectContaining({ method: "PATCH" }),
    ));
    const request = apiMock.mock.calls[0]?.[1] as RequestInit;
    expect(JSON.parse(String(request.body))).toMatchObject({
      region: "Санкт-Петербург",
      keywords: ["кофе", "чай"],
    });
    expect(await screen.findByText("监控设置已保存")).toBeInTheDocument();
    expect(reload).toHaveBeenCalled();
  });

  it("creates a collection job and refreshes after immediate completion", async () => {
    apiMock
      .mockResolvedValueOnce({ job_id: successfulJob.id, status: "queued" })
      .mockResolvedValueOnce(successfulJob);
    renderStatus(makeStatus());

    fireEvent.click(screen.getByRole("button", { name: "立即采集" }));

    await waitFor(() => expect(apiMock).toHaveBeenNthCalledWith(
      1,
      `/competitors/${product.id}/collect`,
      { method: "POST", body: "{}" },
    ));
    await waitFor(() => expect(apiMock).toHaveBeenNthCalledWith(
      2,
      `/collection-jobs/${successfulJob.id}`,
    ));
    expect(await screen.findByText(`采集任务 #${successfulJob.id} 已创建`)).toBeInTheDocument();
    expect(reload).toHaveBeenCalled();
  });

  it("polls a running job and exposes a terminal failure", async () => {
    vi.useFakeTimers();
    const runningJob: CollectionJob = { ...successfulJob, status: "running", finished_at: null };
    const failedJob: CollectionJob = {
      ...runningJob,
      status: "failed",
      error_code: "structure_changed",
      error_message: "页面结构发生变化",
    };
    apiMock.mockResolvedValue(failedJob);
    renderStatus(makeStatus({ latest_job: runningJob }));

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000);
    });

    expect(apiMock).toHaveBeenCalledWith(`/collection-jobs/${runningJob.id}`);
    expect(screen.getByText("页面结构发生变化")).toBeInTheDocument();
    expect(screen.getByText("失败")).toBeInTheDocument();
    expect(reload).toHaveBeenCalled();
  });

  it("shows the sample gate, snapshot history, ranking history and source distinctions", () => {
    renderStatus(makeStatus({
      collected_field_count: 5,
      snapshots: [{
        id: 5,
        product_id: product.id,
        observed_at: "2026-07-22T02:00:00Z",
        price: 999,
        original_price: 1299,
        discount_percent: 0.23,
        rating: 4.8,
        review_count: 321,
        availability_status: "available",
        delivery_text: null,
        promotion_labels: ["Скидка"],
        collection_status: "success",
        payload_hash: "abc",
        first_seen_at: "2026-07-22T02:00:00Z",
        last_seen_at: "2026-07-22T02:00:00Z",
      }],
      rankings: [{
        id: 8,
        product_id: product.id,
        keyword: "кофе",
        region: "Москва",
        observed_at: "2026-07-22T02:00:00Z",
        organic_position: 17,
        page_number: 1,
        sponsored_detected: null,
        sponsored_position: null,
        evidence: { selector_version: "fixture-v2", sponsored_status: "unknown" },
        collection_status: "success",
        selector_version: "fixture-v2",
      }],
    }));

    expect(screen.getByText("样本不足，至少需要 3 次有效公开观察，并覆盖 2 个不同时间点。")).toBeInTheDocument();
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
    expect(screen.getByText("公开观察数据")).toBeInTheDocument();
    expect(screen.getByText("估算")).toBeInTheDocument();
    expect(screen.getByText("Скидка")).toBeInTheDocument();
    expect(screen.getByText("abc")).toBeInTheDocument();
    expect(screen.getAllByText("кофе")).toHaveLength(2);
    expect(screen.getByText("17")).toBeInTheDocument();
    expect(screen.getByText("未知")).toBeInTheDocument();
    expect(screen.getByText("查看证据")).toBeInTheDocument();
  });
});
