import type { Evidence, CoreDraft } from './types';
export type TenantRole = 'owner' | 'reviewer' | 'editor' | 'viewer';
export interface Membership { tenant_id: string; name: string; role: TenantRole }
export interface AccountState { authenticated: boolean; user?: { id?: string; email: string }; memberships: Membership[]; active_tenant_id?: string; capabilities: string[]; mfa_pending?: boolean; email_verified?: boolean; mfa?: { enabled: boolean; recent: boolean } }
export interface TeamMember { account_id: string; email: string; role: TenantRole }
export interface MemberInvitation { email: string; role: TenantRole; created_at: string }
export interface PlatformCapabilities { uploads: { max_bytes: number; media_types: string[]; csv_columns: string[] }; retrieval: { methods: string[]; context_max_chars: number }; benchmark: { review_status: string } }
export interface SourceVersion { revision_id: string; metadata: Record<string, unknown>; content_hash: string; created_at: string; current: boolean; passages: { passage_id: string; label: string; value: string; text: string; page: string }[] }
export interface ContextResult { method: string; available: boolean; results: Evidence[]; context: { selected: Evidence[]; excluded: { passage_id: string; reason: string }[]; budget_chars: number; used_chars: number; snapshot_hash: string; authority: string }; retrieval: Record<string, unknown> }
export interface UploadRecord { id: string; product_id: string | null; source_id: string; filename: string; media_type: string; content_hash: string; metadata: Record<string, unknown>; created_at: string }
export interface ImageReview { id: string; upload_id: string; product_id: string; purpose: string; observation: string; alt: string; function?: string; approved: boolean; created_at: string }
export interface Relation { id: string; subject_id: string; predicate: string; object_id: string; revision_id: string; status: string; valid_from: string; valid_to: string | null }
export interface Intelligence { product_id: string; contradictions: { label: string; passage_ids: string[]; values: string[]; reason: string }[]; blocked_claims: { passage_id: string; reason: string }[]; relations: Relation[]; image_reviews: ImageReview[]; json_ld: { available: boolean; blocked: string[]; document: Record<string, unknown> | null; provenance: Record<string, Evidence> }; drafts: CoreDraft[] }
export interface StoreStatus { configured: boolean; connection: null | { shop: string; shop_id: string; status: string; scopes: string[]; updated_at: string }; syncs: { id: string; status: string; products?: number }[]; webhooks: { total: number; latest: string | null } }
export interface Benchmark { dataset_version: string; dataset_hash: string; review_status: string; split: string; results: { method: string; available: boolean; total: number; answerable: number; recall_at_10: number | null; ndcg_at_10: number | null; abstention_accuracy: number | null; latency_ms_p50: number | null; latency_ms_p95: number | null }[]; notice: string }
export interface BenchmarkDataset { version: string; hash: string; review_status: string; agent_review_status?: string; human_review_status?: string; license: string; products: { id: string; name: string; family: string; split: string }[]; questions: { id: string; product_id: string; split: string; query: string; expected_source_id: string | null; expected_label?: string | null; expected_abstain: boolean; reviewed: boolean }[]; images: { id: string; product_id: string; path: string; purpose: string; usage_context?: string; function?: string; destination?: string; expected_alt: string; reviewed: boolean }[]; catalog?: { products: { id: string; claims: { label: string; value: string; sourceId: string; passage: string; page: string }[] }[]; sources: Record<string, unknown>[] }; reviews?: Record<string, unknown>[] }
export interface Publication {
  id: string; draft_id: string; product_id: string; shop: string; remote_id: string; field: string;
  before_value: string; target_value: string; status: string; error: string | null; expires_at: string;
  created_at: string; confirmed_at: string | null; completed_at: string | null; reversed_at: string | null;
}
export interface PublishingStatus {
  enabled: boolean; paused: boolean | null; store: string | null; preview_seconds: number;
  target: { shop: string; imported_at: string | null; products: number } | null;
  publications: Publication[];
}

export type RegistryExperiment = {
  id: string; kind: 'embedding' | 'sft-adapter' | 'dpo-adapter' | 'ranking' | 'agent-workflow'; title: string;
  base: { repository: string; revision: string; licence: string };
  dataset: string; seed: number | null; configuration: Record<string, unknown>; train_seconds: number | null;
  environment: { cuda?: boolean } & Record<string, unknown>; evaluation_split: string;
  base_metrics: Record<string, unknown> | null; candidate_metrics: Record<string, unknown>;
  artifact_files: { path: string; sha256: string }[]; promotion: string; promotion_reason: string;
  card: { intended_use: string; data: string; limits: string[] };
};
export type ModelRegistry = {
  version: number; generated_at: string; hash: string; deferred: string[]; not_run?: string[]; experiments: RegistryExperiment[];
  datasets: { id: string; labels: string; seed: number; splits: Record<string, { rows: number }>; leakage: Record<string, number>; template_overlap?: Record<string, number> }[];
  production: { retrieval: string; embedding_model: string | null; answering: string };
};

export type RecommendationResult = {
  method: 'keyword' | 'hybrid'; dense_available: boolean; diversity: number; considered: number;
  excluded: Record<string, number>;
  results: { product_id: string; name: string | null; category: string | null; relevance: number; mmr: number;
    parts: { lexical: number; dense: number }; constraints: Record<string, boolean>;
    explanation: (Evidence & { matched_terms: string[] })[] }[];
};
