export type Sign = "Positive" | "Negative" | "Neutral" | "Mixed";
export const signs: Sign[] = ["Positive", "Mixed", "Neutral", "Negative"];
export type Actor = {
  can_edit_store?: boolean;
  actor: string;
  csrf_token: string;
  roles: string[];
};
export type Node = {
  id: string;
  label: string;
  definition: string;
  category: string;
  parent_id: string | null;
  aliases: string[];
};
export type Brand = {
  brand_id: string;
  brand_name: string;
  attributes: Node[];
  supported_languages: string[];
  config_version: string;
};
export type Store = {
  store_id: string;
  brand_id: string;
  business_category: string;
  business_name: string;
  brand_name: string;
  attributes: Node[];
  services: string[];
  config_version: string;
  taxonomy_version: string;
  schema_version: string;
  business_description: string | null;
};
export type Span = { quote: string; start: number; end: number };
export type Aspect = {
  attribute_id: string;
  attribute: string;
  parent_attribute: string | null;
  attribute_category: string;
  mention: string;
  sentiment: Sign;
  sentiment_confidence: number | null;
  evidence: Span[];
  importance: string;
  rationale: string;
  customer_feedback: string;
  recommended_improvement_area: string | null;
};
export type Analysis = {
  store_id: string;
  analysis_id: string;
  review_ref: string;
  revision: number;
  review_id: string;
  review_text: string;
  source: string;
  star_rating: number | null;
  language: string;
  review_date: string | null;
  processed_at: string;
  overall_sentiment: Sign;
  overall_confidence: number | null;
  overall_evidence: Span[];
  customer_experience: string;
  customer_intent: string | null;
  complaint_categories: string[];
  ai_analysis: string;
  uncertainty_reasons: string[];
  attributes: Aspect[];
  unmentioned_attribute_ids: string[];
  taxonomy_version: string;
  provenance: {
    origin: string;
    model_id: string;
    prompt_version: string;
    trace_id: string;
  };
};
export type Job = {
  sample: boolean;
  job_id: string;
  created: string;
  status: string;
  trace_id: string;
  counts: { succeeded: number; total: number; failed: number };
  rows: {
    row: number;
    review_id: string | null;
    status: string;
    result_id: string | null;
    attempt: number;
    next_attempt: string | null;
    error: null | { message: string; retryable: boolean };
  }[];
};
export type Counts = Partial<Record<Sign, number>>;
type Stats = {
  total: number;
  counts: Counts;
  attributes: {
    id: string;
    label: string;
    mentions: number;
    counts: Counts;
    recurring: Sign[];
    suggestions: string[];
  }[];
};
export type Insights = Stats & { previous: Stats | null };
export type Preview = {
  valid: number;
  invalid: number;
  duplicates: number;
  headers: string[];
  rows: { row: number; error: string }[];
};
export type Page<T> = { items: T[]; next_cursor: number | null };
let csrf = "";
export function setToken(a: Actor) {
  csrf = a.csrf_token;
}
export async function call<T>(
  path: string,
  data?: object,
  method = data ? "POST" : "GET",
  version?: string,
): Promise<T> {
  const headers: Record<string, string> = {
    "X-CSRF-Token": csrf,
    "Idempotency-Key": crypto.randomUUID(),
  };
  if (version) headers["If-Match"] = '"' + version + '"';
  let body;
  if (data instanceof FormData) body = data;
  else if (data) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify({ schema_version: "1.0", ...data });
  }
  const res = await fetch("/v1/" + path, { headers, method, body });
  if (!res.ok) {
    const e = (await res.json()).error;
    throw Error(e?.message ?? "Request failed");
  }
  if (path.split("?")[0] === "exports") return (await res.blob()) as T;
  return res.json();
}
export function business(store: Store) {
  const obj = { ...store } as Partial<Store>;
  delete obj.schema_version;
  delete obj.taxonomy_version;
  delete obj.attributes;
  return obj;
}
