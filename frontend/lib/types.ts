/**
 * Shared TypeScript types for the GhostForge AI frontend.
 *
 * These mirror the backend API response shapes consumed by every page.
 */

// ---------------------------------------------------------------------------
// Agents
// ---------------------------------------------------------------------------

export interface AgentInfo {
  name: string;
  status: string;
  healthy: boolean;
  agent_type: string;
  capabilities: string[];
  version: string;
}

// ---------------------------------------------------------------------------
// Alerts
// ---------------------------------------------------------------------------

export interface AlertStatsResponse {
  total: number;
  by_severity: Record<string, number>;
  by_status: Record<string, number>;
}

export interface AlertSummary {
  id: number;
  severity: string;
  title: string;
  source: string;
  status: string;
  created_at: string;
}

export interface AlertPaginatedResponse {
  alerts: AlertSummary[];
  pages: number;
  page: number;
}

export interface MitreMapping {
  tactic?: string;
  technique_id: string;
  technique_name: string;
  confidence?: number;
}

export interface AlertNote {
  id: number;
  author_id: number;
  content: string;
  note_type: string;
  created_at: string;
}

export interface AlertDetailResponse {
  id: number;
  severity: string;
  status: string;
  title: string;
  description: string;
  source: string;
  confidence: number;
  event_timestamp: string;
  created_at: string;
  updated_at?: string;
  case_id?: number | null;
  assigned_to?: number | null;
  is_false_positive?: boolean;
  fp_reason?: string | null;
  fp_feedback?: string | null;
  notes?: AlertNote[];
  mitre_mappings: MitreMapping[];
}

// ---------------------------------------------------------------------------
// Cases
// ---------------------------------------------------------------------------

export interface CaseStatsResponse {
  total: number;
  by_status: Record<string, number>;
  active_cases: number;
}

export interface CaseSummary {
  id: number;
  severity: string;
  title: string;
  status: string;
  alert_count: number;
  created_at: string;
}

export interface CasePaginatedResponse {
  cases: CaseSummary[];
  pages: number;
  page: number;
}

export interface CaseAlertRef {
  id: number;
  alert_id: number | string;
}

export interface CaseNote {
  id: number;
  case_id: number;
  author_id: number;
  content: string;
  note_type: string;
  is_internal: boolean;
  created_at: string;
  updated_at: string;
}

export interface TimelineEntry {
  id: number;
  created_at: string;
  description: string;
  action: string;
}

export interface CaseDetailResponse {
  id: number;
  title: string;
  severity: string;
  status: string;
  description: string;
  mitre_tactics?: string[];
  mitre_techniques?: string[];
  alerts: CaseAlertRef[];
  notes?: CaseNote[];
  timeline: TimelineEntry[];
}

// ---------------------------------------------------------------------------
// IOCs
// ---------------------------------------------------------------------------

export interface IOCStatsResponse {
  total: number;
  by_type: Record<string, number>;
  by_severity?: Record<string, number>;
  by_status?: Record<string, number>;
  by_tlp?: Record<string, number>;
  total_correlations?: number;
  active_feeds?: number;
}

export interface IOCSummary {
  id: number;
  ioc_type: string;
  ioc_value: string;
  description?: string | null;
  threat_actor?: string | null;
  malware_family?: string | null;
  severity: string;
  tlp_level: string;
  status: string;
  confidence: number;
  tags?: string[] | null;
}

export interface IOCPaginatedResponse {
  iocs: IOCSummary[];
  total?: number;
  pages: number;
  page: number;
}

export interface IOCIngestResponse {
  ingestion_id: string;
  total: number;
  ingested: number;
  duplicates: number;
  errors: number;
  processing_status: string;
  error_details?: string[] | null;
}

export interface RelationshipRef {
  id: number;
  relationship_type: string;
  target_ioc_id: number;
  confidence: number;
}

export interface IOCDetailResponse {
  id: number;
  ioc_type: string;
  ioc_value: string;
  severity: string;
  tlp_level: string;
  status: string;
  confidence: number;
  description: string;
  source: string;
  threat_actor?: string;
  malware_family?: string;
  tags?: string[];
  kill_chain_phase?: string;
  country?: string;
  asn_name?: string;
  enrichment_source?: string | null;
  enrichment_error?: string | null;
  last_enriched_at?: string | null;
  relationships: RelationshipRef[];
}

// ---------------------------------------------------------------------------
// Approvals
// ---------------------------------------------------------------------------

export interface ApprovalStatsResponse {
  total: number;
  pending: number;
  approved: number;
  denied: number;
  expired: number;
  approval_rate: number;
}

export interface ApprovalSummary {
  id: number;
  title: string;
  action_type: string;
  status: string;
  approved_votes: number;
  required_votes: number;
  expires_at: string | null;
}

export interface ApprovalPaginatedResponse {
  approvals: ApprovalSummary[];
  pages: number;
  page: number;
}

export interface VoteEntry {
  id: number;
  voter_id?: number;
  vote: string;
  voter_role: string;
  reason: string;
}

export interface ApprovalDetailResponse {
  id: number;
  title: string;
  action_type: string;
  status: string;
  requested_by?: number;
  organization_id?: number | null;
  required_roles?: string[];
  description: string;
  risk_justification: string;
  required_votes: number;
  approved_votes: number;
  denied_votes: number;
  expires_at: string | null;
  votes: VoteEntry[];
}

export interface UserOrgPermissions {
  organization_id: number;
  organization_role: number | null;
  permissions: string[];
}

export interface UserPermissionsResponse {
  user_id: number;
  is_superuser: boolean;
  organizations: UserOrgPermissions[];
}

// ---------------------------------------------------------------------------
// Browser automation
// ---------------------------------------------------------------------------

export interface BrowserToolInfo {
  name: string;
  healthy: boolean;
  version: string;
  supported_actions: string[];
}

export interface BrowserActionResult {
  success: boolean;
  screenshot_data?: string;
  text?: string;
  data?: unknown;
  html?: string;
  error?: string;
  url?: string;
  title?: string;
  has_screenshot?: boolean;
  execution_time_ms?: number;
}
