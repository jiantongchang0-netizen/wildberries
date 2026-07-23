export type FieldSource = "json_ld" | "visible_dom" | "manual";
export type FieldConfidence = "high" | "medium" | "low";
export type ObservationType = "product" | "search_position";
export type CapturedValue = string | number | boolean | string[] | null;

export type CapturedField = {
  value: CapturedValue;
  source: FieldSource;
  confidence: FieldConfidence;
  selector_version: string;
  warning: string | null;
  original_parsed_value?: CapturedValue;
  manual_value?: CapturedValue;
};

export type ObservationPayload = {
  observation_type: ObservationType;
  source_url: string;
  client_observed_at: string;
  fields: Record<string, CapturedField>;
  confirmed: boolean;
  create_competitor: boolean;
};

export type PreviewResponse = {
  observation_type: ObservationType;
  valid: boolean;
  normalized_fields: Record<string, CapturedValue>;
  field_metadata: Record<string, CapturedField>;
  errors: string[];
  warnings: string[];
  low_confidence_fields: string[];
  product_id: number | null;
  product_exists: boolean;
  ownership_type: string | null;
  can_create_competitor: boolean;
};

export type CommitResponse = {
  observation_type: ObservationType;
  product_id: number;
  snapshot_id: number | null;
  ranking_id: number | null;
  observed_at: string;
  client_observed_at: string;
  data_source: "manual_browser_capture";
  duplicate: boolean;
  existing_snapshot_id: number | null;
};

export type SearchReadInput = {
  keyword: string;
  region: string;
  targetNmId: number;
  pageNumber: number;
};

export type ContentReadRequest = {
  type: "READ_CURRENT_PAGE";
  search?: SearchReadInput;
};

export type ContentReadResponse =
  | { ok: true; payload: ObservationPayload }
  | { ok: false; error: string };

export type StoredDevice = {
  deviceId: number;
  deviceName: string;
  deviceToken: string;
  tokenMasked: string;
};
