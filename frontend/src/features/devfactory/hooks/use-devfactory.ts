/**
 * DevFactory React Query Hooks
 *
 * Custom hooks for fetching and managing DevFactory data with caching and automatic refetching.
 */

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  fetchDevFactoryPipelines,
  fetchDevFactoryPipeline,
  createDevFactoryPipeline,
  approveDevFactoryPhase,
  pauseDevFactoryPipeline,
  resumeDevFactoryPipeline,
  cancelDevFactoryPipeline,
  relaunchDevFactoryPipeline,
  fetchDevFactoryWorkflows,
  fetchDevFactoryArtifacts,
  fetchDevFactoryDiff,
  fetchDevFactoryMetrics
} from "@/lib/api-client";
import type { CreatePipelineInput, ApprovalDecision } from "../types";

/**
 * Fetch list of pipelines with optional filters
 */
export function usePipelines(filters?: {
  status?: string;
  workflow_template?: string;
  workspace_uid?: string;
  page?: number;
  page_size?: number;
}) {
  return useQuery({
    queryKey: ["devfactory", "pipelines", filters],
    queryFn: () => fetchDevFactoryPipelines(filters),
    staleTime: 10000, // 10 seconds
    refetchInterval: 30000 // Refetch every 30 seconds for real-time updates
  });
}

/**
 * Fetch detailed information about a specific pipeline
 */
export function usePipeline(requestId: string | undefined) {
  return useQuery({
    queryKey: ["devfactory", "pipeline", requestId],
    queryFn: () => fetchDevFactoryPipeline(requestId!),
    enabled: !!requestId,
    staleTime: 5000, // 5 seconds
    refetchInterval: 10000 // Refetch every 10 seconds for real-time updates
  });
}

/**
 * Fetch workflow templates
 */
export function useWorkflowTemplates() {
  return useQuery({
    queryKey: ["devfactory", "workflows"],
    queryFn: fetchDevFactoryWorkflows,
    staleTime: 300000 // 5 minutes (templates rarely change)
  });
}

/**
 * Fetch artifacts for a pipeline
 */
export function useArtifacts(requestId: string | undefined) {
  return useQuery({
    queryKey: ["devfactory", "artifacts", requestId],
    queryFn: () => fetchDevFactoryArtifacts(requestId!),
    enabled: !!requestId,
    staleTime: 30000 // 30 seconds
  });
}

/**
 * Fetch git diff for a pipeline
 */
export function useDiff(requestId: string | undefined) {
  return useQuery({
    queryKey: ["devfactory", "diff", requestId],
    queryFn: () => fetchDevFactoryDiff(requestId!),
    enabled: !!requestId,
    staleTime: 60000 // 1 minute
  });
}

/**
 * Fetch metrics for a pipeline
 */
export function useMetrics(requestId: string | undefined) {
  return useQuery({
    queryKey: ["devfactory", "metrics", requestId],
    queryFn: () => fetchDevFactoryMetrics(requestId!),
    enabled: !!requestId,
    staleTime: 30000 // 30 seconds
  });
}

/**
 * Create a new pipeline (mutation)
 */
export function useCreatePipeline() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (input: CreatePipelineInput) => createDevFactoryPipeline(input),
    onSuccess: () => {
      // Invalidate pipelines list to refetch
      queryClient.invalidateQueries({ queryKey: ["devfactory", "pipelines"] });
    }
  });
}

/**
 * Approve or reject a phase (mutation)
 */
export function useApprovePhase() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      requestId,
      phaseId,
      decision
    }: {
      requestId: string;
      phaseId: string;
      decision: ApprovalDecision;
    }) => approveDevFactoryPhase(requestId, phaseId, decision),
    onSuccess: (_, variables) => {
      // Invalidate pipeline detail to refetch updated status
      queryClient.invalidateQueries({ queryKey: ["devfactory", "pipeline", variables.requestId] });
      queryClient.invalidateQueries({ queryKey: ["devfactory", "pipelines"] });
    }
  });
}

/**
 * Pause a pipeline (mutation)
 */
export function usePausePipeline() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (requestId: string) => pauseDevFactoryPipeline(requestId),
    onSuccess: (_, requestId) => {
      queryClient.invalidateQueries({ queryKey: ["devfactory", "pipeline", requestId] });
      queryClient.invalidateQueries({ queryKey: ["devfactory", "pipelines"] });
    }
  });
}

/**
 * Resume a pipeline (mutation)
 */
export function useResumePipeline() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (requestId: string) => resumeDevFactoryPipeline(requestId),
    onSuccess: (_, requestId) => {
      queryClient.invalidateQueries({ queryKey: ["devfactory", "pipeline", requestId] });
      queryClient.invalidateQueries({ queryKey: ["devfactory", "pipelines"] });
    }
  });
}

/**
 * Cancel a pipeline (mutation)
 */
export function useCancelPipeline() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ requestId, reason }: { requestId: string; reason?: string }) =>
      cancelDevFactoryPipeline(requestId, reason),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["devfactory", "pipeline", variables.requestId] });
      queryClient.invalidateQueries({ queryKey: ["devfactory", "pipelines"] });
    }
  });
}

/**
 * Relaunch a pipeline (mutation)
 */
export function useRelaunchPipeline() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (requestId: string) => relaunchDevFactoryPipeline(requestId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["devfactory", "pipelines"] });
    }
  });
}
