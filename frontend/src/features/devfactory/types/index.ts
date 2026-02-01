/**
 * DevFactory TypeScript Types
 *
 * Type definitions for DevFactory pipelines, phases, workflows, and related entities.
 */

export type PipelineStatus =
  | "pending"
  | "running"
  | "paused"
  | "completed"
  | "failed"
  | "cancelled"
  | "awaiting_approval";

export type PhaseStatus =
  | "pending"
  | "running"
  | "completed"
  | "failed"
  | "skipped"
  | "awaiting_approval";

export type ValidationMode = "YOLO" | "YOLO_LIGHT" | "VALIDATION";

export interface WorkflowStep {
  id: string;
  name?: string;
  depends_on?: string[];
  on_success?: string;
  on_failure?: string;
}

export interface WorkflowDefinition {
  steps: WorkflowStep[];
}

export interface PipelineMetadata {
  pipeline?: WorkflowDefinition;
  [key: string]: unknown;
}

export function isWorkflowDefinition(value: unknown): value is WorkflowDefinition {
  if (!value || typeof value !== "object") return false;
  const steps = (value as { steps?: unknown }).steps;
  if (!Array.isArray(steps)) return false;
  return steps.every((step) => {
    if (!step || typeof step !== "object") return false;
    const id = (step as { id?: unknown }).id;
    return typeof id === "string" && id.length > 0;
  });
}

export interface WorkflowTemplate {
  id: string;
  name: string;
  version: string;
  description: string;
  template_yaml: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface PhaseMetrics {
  ai_cost_usd?: number;
  duration_seconds?: number;
  token_usage?: {
    input_tokens?: number;
    output_tokens?: number;
    total_tokens?: number;
  };
}

export interface Phase {
  id: string;
  name: string;
  description?: string;
  status: PhaseStatus;
  started_at?: string;
  completed_at?: string;
  error?: string;
  artifacts?: Artifact[];
  metrics?: PhaseMetrics;
  requires_approval?: boolean;
}

export interface Artifact {
  path: string;
  type: string;
  size?: number;
  content?: string;
}

export interface PipelineSummary {
  phases_completed: number;
  phases_total: number;
  duration_seconds: number;
  cost_usd: number;
  awaiting_approval: boolean;
  current_phase?: string;
}

export interface Pipeline {
  request_id: string;
  workflow_template: string;
  workflow_definition?: WorkflowDefinition | null; // Parsed workflow YAML/JSON
  validation_mode: ValidationMode;
  status: PipelineStatus;
  current_phase: string | null;
  phases: Phase[];
  visited_phases?: string[]; // Execution history
  summary: PipelineSummary;
  prompt: string;
  project_repository: string;
  project_branch: string;
  created_at: string;
  updated_at: string;
  metadata?: PipelineMetadata;
}

export interface PipelineListItem {
  request_id: string;
  workflow_template: string;
  status: PipelineStatus;
  prompt: string;
  summary: {
    phases_completed: number;
    phases_total: number;
    duration_seconds: number;
    cost_usd: number;
    awaiting_approval: boolean;
  };
  created_at: string;
  updated_at: string;
}

export interface PipelinesResponse {
  pipelines: PipelineListItem[];
  total: number;
  page?: number;
  page_size?: number;
}

export interface CreatePipelineInput {
  workflow_template: string;
  prompt: string;
  validation_mode: ValidationMode;
  project_repository: string;
  project_branch: string;
  workspace_uid?: string; // Optional: defaults to user's active workspace
  attachments?: File[];
  llmProvider?: "openai" | "ollama" | "google" | "azure_openai";
  llmModel?: string;
  reasoningEffort?: "low" | "medium" | "high";
  reasoningCheck?: boolean;
}

export interface ApprovalDecision {
  action: "approve" | "reject" | "request_changes";
  feedback?: string;
  requested_changes?: string[];
}

export interface PipelineEvent {
  event: string;
  timestamp: string;
  phase?: string;
  data?: Record<string, unknown>;
}

export interface PipelineDiff {
  diff: string;
  files_changed: number;
  insertions: number;
  deletions: number;
}

export interface PipelineMetrics {
  ai_cost_usd: number;
  human_cost_equivalent_usd: number;
  roi_ratio: number;
  total_duration_seconds: number;
  phases: Array<{
    phase: string;
    ai_cost_usd: number;
    duration_seconds: number;
    token_usage?: {
      input_tokens: number;
      output_tokens: number;
      total_tokens: number;
    };
  }>;
}

export interface ArtifactTree {
  name: string;
  path: string;
  type: "file" | "directory";
  children?: ArtifactTree[];
}
