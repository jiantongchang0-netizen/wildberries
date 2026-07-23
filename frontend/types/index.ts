export type MetricSet = {
  impressions: number | null;
  clicks: number | null;
  add_to_cart: number | null;
  orders: number | null;
  spend: number | null;
  advertising_revenue: number | null;
  ctr: number | null;
  cpc: number | null;
  cpm: number | null;
  add_to_cart_rate: number | null;
  conversion_rate: number | null;
  cpo: number | null;
  roas: number | null;
  drr: number | null;
};

export type Dashboard = {
  source: "demo" | "official_api";
  timezone: string;
  currency: string;
  date_from: string;
  date_to: string;
  summary: MetricSet;
  trend: Array<MetricSet & { date: string }>;
  last_sync_at: string | null;
  last_successful_sync_at: string | null;
  coverage_date_from: string | null;
  coverage_date_to: string | null;
  completeness_percent: number;
  anomaly_count: number;
  data_quality_status: "valid" | "warning" | "invalid" | "unknown";
  is_demo: boolean;
  official_api_data: boolean;
  includes_estimates: boolean;
  products_count: number;
  campaigns_count: number;
};

export type Product = {
  id: number;
  nm_id: number;
  wb_url: string;
  vendor_code: string | null;
  title: string | null;
  brand: string | null;
  seller_name: string | null;
  ownership_type: "own" | "competitor";
  current_price: number | null;
  original_price: number | null;
  discount_percent: number | null;
  rating: number | null;
  review_count: number | null;
  image_url: string | null;
  created_at: string;
  updated_at: string;
};

export type PaginatedProducts = { items: Product[]; total: number; page: number; page_size: number; pages: number };

export type Campaign = {
  id: number;
  external_campaign_id: number;
  campaign_name: string;
  campaign_type: string | null;
  payment_model: string | null;
  status: string;
  daily_budget: number | null;
  total_budget: number | null;
  last_synced_at: string | null;
};

export type SearchCluster = {
  id: number;
  campaign_id: number;
  product_id: number;
  cluster_name: string;
  stat_date: string;
  impressions: number | null;
  clicks: number | null;
  spend: number | null;
  ctr: number | null;
  cpc: number | null;
  cpm: number | null;
  add_to_cart: number | null;
  orders: number | null;
  conversion_rate: number | null;
};

export type Recommendation = {
  id: number;
  entity_type: string;
  entity_id: number;
  recommendation_type: string;
  title: string;
  explanation: string;
  evidence: Record<string, unknown>;
  confidence: "low" | "medium" | "high";
  severity: "info" | "warning" | "critical";
  created_at: string;
  acknowledged_at: string | null;
};

export type SyncJob = {
  id: number;
  job_type: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  records_processed: number;
  error_message: string | null;
  retry_count: number;
  duration_ms: number | null;
  details: Record<string, unknown> | null;
};

export type DataQualityIssue = {
  code: string;
  status: "valid" | "warning" | "invalid" | "unknown";
  scope: string;
  stat_date: string | null;
  observed_value: string | null;
  message: string;
};

export type DataQualityReport = {
  status: "valid" | "warning" | "invalid" | "unknown";
  generated_at: string;
  date_from: string;
  date_to: string;
  coverage_date_from: string | null;
  coverage_date_to: string | null;
  completeness_percent: number;
  anomaly_count: number;
  last_successful_sync_at: string | null;
  is_demo: boolean;
  official_api_data: boolean;
  includes_estimates: boolean;
  issues: DataQualityIssue[];
};

export type MetricReconciliationReport = {
  date_from: string;
  date_to: string;
  currency: string;
  spend_tax_treatment: "unknown" | "tax_included" | "tax_excluded";
  order_scope: string;
  items: Array<{
    metric: string;
    platform_raw_value: number | null;
    local_value: number | null;
    difference: number | null;
    difference_percent: number | null;
    unit: string;
    possible_reason: string;
  }>;
};

export type Health = {
  status: string;
  database: string;
  demo_mode: boolean;
  external_api: string;
  public_collector: string;
  latest_sync: SyncJob | null;
  api_error_count: number;
  rate_limit_count: number;
  collector_failure_count: number;
};

export type ProductSnapshot = {
  id: number;
  product_id: number;
  observed_at: string;
  client_observed_at: string | null;
  price: number | null;
  original_price: number | null;
  discount_percent: number | null;
  rating: number | null;
  review_count: number | null;
  availability_status: string | null;
  delivery_text: string | null;
  promotion_labels: string[] | null;
  collection_status: string;
  data_source: string;
  collector_version: string | null;
  selector_version: string | null;
  source_url: string | null;
  title: string | null;
  brand: string | null;
  seller_name: string | null;
  main_image_url: string | null;
  region: string | null;
  notes: string | null;
  field_confidence: Record<string, "high" | "medium" | "low"> | null;
  parse_warnings: string[] | null;
  payload_hash: string | null;
  first_seen_at: string;
  last_seen_at: string;
  deleted_at: string | null;
  deleted_by: string | null;
  deletion_reason: string | null;
};
