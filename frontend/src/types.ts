export interface User {
  id: string;
  email: string;
  full_name: string | null;
  timezone: string;
  email_verified_at: string | null;
  created_at: string;
}

export interface AuthResponse {
  user: User;
  csrf_token: string;
}

export type AssignmentStatus =
  | "new"
  | "analyzing"
  | "needs_info"
  | "ready_for_review"
  | "ready"
  | "draft_ready"
  | "approved"
  | "file_ready"
  | "submitted";

export type ReminderType = "before_24h" | "before_3h";
export type ReminderStatus = "pending" | "triggered" | "read" | "cancelled";

export interface Reminder {
  id: string;
  assignment_id: string;
  user_id: string;
  reminder_type: ReminderType;
  deadline_snapshot_at: string;
  scheduled_for: string;
  status: ReminderStatus;
  triggered_at: string | null;
  read_at: string | null;
  course_name: string;
  assignment_title: string;
}

export interface ReminderList {
  items: Reminder[];
  unread_count: number;
}

export type ExtractStatus =
  | "pending"
  | "ready"
  | "text_not_found"
  | "limit_exceeded"
  | "password_required"
  | "failed";

export interface AssignmentFile {
  id: string;
  assignment_id: string;
  original_name: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  extract_status: ExtractStatus;
  page_count: number | null;
  extract_error: string | null;
  text_preview: string | null;
  created_at: string;
}

export interface AssignmentFileText {
  id: string;
  assignment_id: string;
  original_name: string;
  extract_status: ExtractStatus;
  page_count: number | null;
  extract_error: string | null;
  extracted_text: string | null;
}

export interface ClarificationItem {
  id: string;
  assignment_id: string;
  analysis_id: string;
  field_key: string;
  question_text: string;
  status: "open" | "answered";
  answer_text: string | null;
  asked_at: string;
  answered_at: string | null;
}

export interface AssignmentAnalysis {
  id: string;
  assignment_id: string;
  provider: string;
  model_name: string;
  task_type: string;
  topic: string;
  requirements_json: string[];
  missing_fields_json: string[];
  confidence: number;
  evidence_json: string[];
  result_status: string;
  created_at: string;
}

export interface UsageSummary {
  total_runs: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_estimated_cost_usd: number;
}

export interface AnalysisOverview {
  assignment_id: string;
  assignment_status: AssignmentStatus;
  latest_analysis: AssignmentAnalysis | null;
  clarifications: ClarificationItem[];
  usage_summary: UsageSummary;
}

export interface DraftSection {
  heading: string;
  content: string;
}

export interface AssignmentDraft {
  id: string;
  assignment_id: string;
  analysis_id: string | null;
  version: number;
  provider: string;
  model_name: string;
  title: string;
  sections_json: DraftSection[];
  content_markdown: string;
  unverified_sources_note: string | null;
  status: string;
  created_at: string;
}

export interface GeneratedDocument {
  id: string;
  assignment_id: string;
  draft_id: string;
  draft_version: number;
  file_name: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  template_id: string;
  created_at: string;
}

export interface Assignment {
  id: string;
  course_name: string;
  title: string;
  instructions: string | null;
  deadline_at: string;
  status: AssignmentStatus;
  external_source?: string | null;
  created_at: string;
  updated_at: string;
  files: AssignmentFile[];
}

export interface AssignmentCreatePayload {
  course_name: string;
  title: string;
  instructions: string | null;
  deadline_at: string;
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  database: {
    engine: string;
    connected: boolean;
    detail: string;
  };
}

export interface HemisSyncResponse {
  base_url: string;
  semesters_checked: string[];
  created_count: number;
  updated_count: number;
  skipped_submitted_count: number;
  files_imported_count: number;
  skipped_files_count: number;
  auto_sync_enabled: boolean;
}

export interface HemisConnection {
  connected: boolean;
  base_url: string | null;
  hemis_login: string | null;
  auto_sync_enabled: boolean;
  sync_interval_minutes: number;
  skip_submitted: boolean;
  sync_status: string | null;
  last_error: string | null;
  last_synced_at: string | null;
  next_sync_at: string | null;
}

export interface PaidPlan {
  code: string;
  name: string;
  amount_uzs: number;
  duration_days: number;
  description: string;
}

export interface SubscriptionInfo {
  plan_code: string;
  plan_name: string;
  status: string;
  starts_at: string;
  expires_at: string;
}

export interface PaymentRequestInfo {
  id: string;
  user_id: string;
  user_email: string | null;
  user_full_name: string | null;
  plan_code: string;
  plan_name: string;
  amount_uzs: number;
  duration_days: number;
  reference_code: string;
  card_last4: string | null;
  status: "pending" | "approved" | "rejected" | string;
  admin_note: string | null;
  reviewed_at: string | null;
  created_at: string;
}

export interface BillingStatus {
  is_admin: boolean;
  has_active_subscription: boolean;
  subscription: SubscriptionInfo | null;
  pending_payment: PaymentRequestInfo | null;
  plans: PaidPlan[];
  payment_card_number: string;
  payment_card_holder: string;
  payment_note: string;
}
