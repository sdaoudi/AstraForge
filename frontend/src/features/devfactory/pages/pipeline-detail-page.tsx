/**
 * Pipeline Detail Page
 *
 * Detailed view of a single pipeline with phases, tabs, and approval controls.
 */

import { useMemo, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import {
  ArrowLeft,
  Play,
  Pause,
  XCircle,
  RefreshCw,
  RotateCcw,
  CheckCircle2,
  Loader2,
  Clock,
  DollarSign,
  AlertCircle
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/cn";
import {
  usePipeline,
  useArtifacts,
  useDiff,
  useMetrics,
  usePausePipeline,
  useResumePipeline,
  useCancelPipeline,
  useRelaunchPipeline
} from "../hooks/use-devfactory";
import { ApprovalCard } from "../components/approval-card";
import { WorkflowGraphFlow } from "../components/workflow-graph-flow";
import { isWorkflowDefinition } from "../types";
import type { Phase } from "../types";
import { getErrorMessage } from "../utils/get-error-message";
import { useRunLogStream } from "@/features/requests/hooks/use-run-log-stream";
import { RunLogViewer } from "@/features/requests/components/run-log-viewer";

function formatDuration(seconds?: number | null): string {
  if (typeof seconds !== "number" || Number.isNaN(seconds)) return "N/A";
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return `${hours}h ${minutes}m`;
}

function formatDecimal(value: number | null | undefined, decimals: number, fallback: string): string {
  if (typeof value !== "number" || Number.isNaN(value)) return fallback;
  return value.toFixed(decimals);
}

function statusIcon(status: string) {
  if (status === "completed") return <CheckCircle2 className="h-5 w-5 text-emerald-500" />;
  if (status === "running") return <Loader2 className="h-5 w-5 text-blue-500 animate-spin" />;
  if (status === "failed") return <AlertCircle className="h-5 w-5 text-red-500" />;
  if (status === "paused") return <Pause className="h-5 w-5 text-orange-500" />;
  if (status === "awaiting_approval") return <AlertCircle className="h-5 w-5 text-yellow-500" />;
  return null;
}

export default function PipelineDetailPage() {
  const { requestId } = useParams<{ requestId: string }>();
  const navigate = useNavigate();
  const [selectedPhase, setSelectedPhase] = useState<Phase | null>(null);

  const { data: pipelineData, isLoading, refetch } = usePipeline(requestId);
  const { data: artifactsData } = useArtifacts(requestId);
  const { data: diffData } = useDiff(requestId);
  const { data: metricsData } = useMetrics(requestId);
  const { events: runLogEvents } = useRunLogStream(requestId ?? "", { enabled: Boolean(requestId) });
  const normalizedRunLogEvents = useMemo(
    () =>
      runLogEvents.map((event) => {
        if (event.type) return event;
        const fallbackType = typeof event.event === "string" ? event.event : undefined;
        return fallbackType ? { ...event, type: fallbackType } : event;
      }),
    [runLogEvents]
  );

  const pauseMutation = usePausePipeline();
  const resumeMutation = useResumePipeline();
  const cancelMutation = useCancelPipeline();
  const relaunchMutation = useRelaunchPipeline();

  if (isLoading) {
    return (
      <div className="flex h-full flex-col p-8">
        <Skeleton className="h-24 w-full mb-6" />
        <div className="grid grid-cols-3 gap-6">
          <Skeleton className="h-96" />
          <Skeleton className="col-span-2 h-96" />
        </div>
      </div>
    );
  }

  if (!pipelineData) {
    return (
      <div className="flex h-full items-center justify-center">
        <div className="text-center">
          <AlertCircle className="h-12 w-12 text-muted-foreground mx-auto mb-4" />
          <h2 className="text-xl font-semibold text-white mb-2">Pipeline not found</h2>
          <p className="text-muted-foreground mb-4">The requested pipeline could not be loaded.</p>
          <Button onClick={() => navigate("/app/dev-factory")}>
            <ArrowLeft className="h-4 w-4 mr-2" />
            Back to Pipelines
          </Button>
        </div>
      </div>
    );
  }

  const pipeline = pipelineData.pipeline;
  const summary = pipelineData.summary;
  const awaitingPhase = pipeline.phases.find((p) => p.status === "awaiting_approval");
  const workflowDefinition =
    (isWorkflowDefinition(pipeline.workflow_definition) && pipeline.workflow_definition) ||
    (isWorkflowDefinition(pipeline.metadata?.pipeline) && pipeline.metadata?.pipeline) ||
    undefined;

  const handlePause = async () => {
    if (!requestId) return;
    try {
      await pauseMutation.mutateAsync(requestId);
      toast.success("Pipeline paused");
    } catch (error: unknown) {
      toast.error("Failed to pause pipeline", {
        description: getErrorMessage(error)
      });
    }
  };

  const handleResume = async () => {
    if (!requestId) return;
    try {
      await resumeMutation.mutateAsync(requestId);
      toast.success("Pipeline resumed");
    } catch (error: unknown) {
      toast.error("Failed to resume pipeline", {
        description: getErrorMessage(error)
      });
    }
  };

  const handleCancel = async () => {
    if (!requestId) return;
    if (!confirm("Are you sure you want to cancel this pipeline? This action cannot be undone.")) {
      return;
    }
    try {
      await cancelMutation.mutateAsync({ requestId });
      toast.success("Pipeline cancelled");
    } catch (error: unknown) {
      toast.error("Failed to cancel pipeline", {
        description: getErrorMessage(error)
      });
    }
  };

  const handleRelaunch = async () => {
    if (!requestId) return;
    if (!confirm("Relaunch this pipeline from the beginning?")) {
      return;
    }
    try {
      const result = await relaunchMutation.mutateAsync(requestId);
      toast.success("Pipeline relaunched");
      navigate(`/app/dev-factory/sessions/${result.request_id}`);
    } catch (error: unknown) {
      toast.error("Failed to relaunch pipeline", {
        description: getErrorMessage(error)
      });
    }
  };

  return (
    <div className="flex h-full flex-col">
      {/* Header */}
      <div className="sticky top-0 z-10 border-b border-white/10 bg-black/50 backdrop-blur-sm px-8 py-6">
        <div className="flex items-start justify-between mb-4">
          <div className="flex-1 min-w-0">
            <Button variant="ghost" size="sm" onClick={() => navigate("/app/dev-factory")} className="mb-3">
              <ArrowLeft className="h-4 w-4 mr-2" />
              Back to Pipelines
            </Button>
            <div className="flex items-center gap-3 mb-2">
              <h1 className="text-2xl font-bold text-white truncate">{pipeline.prompt}</h1>
            </div>
            <div className="flex items-center gap-3">
              <Badge
                className={cn(
                  "rounded-full border gap-1.5",
                  pipeline.status === "completed" && "bg-emerald-500/15 text-emerald-500 border-emerald-500/30",
                  pipeline.status === "running" && "bg-blue-500/15 text-blue-500 border-blue-500/30",
                  pipeline.status === "failed" && "bg-red-500/15 text-red-500 border-red-500/30",
                  pipeline.status === "paused" && "bg-orange-500/15 text-orange-500 border-orange-500/30",
                  pipeline.status === "awaiting_approval" &&
                    "bg-yellow-500/15 text-yellow-500 border-yellow-500/30"
                )}
              >
                {statusIcon(pipeline.status)}
                <span className="capitalize">{pipeline.status.replace(/_/g, " ")}</span>
              </Badge>
              <Badge variant="outline" className="rounded-full">
                {pipeline.workflow_template}
              </Badge>
              <Badge variant="outline" className="rounded-full">
                {pipeline.validation_mode}
              </Badge>
            </div>
          </div>

          {/* Actions */}
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" onClick={() => refetch()}>
              <RefreshCw className="h-4 w-4" />
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={handleRelaunch}
              disabled={relaunchMutation.isPending}
              title="Relaunch pipeline"
              aria-label="Relaunch pipeline"
            >
              {relaunchMutation.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <RotateCcw className="h-4 w-4" />
              )}
            </Button>
            {pipeline.status === "running" && (
              <Button variant="outline" size="sm" onClick={handlePause} disabled={pauseMutation.isPending}>
                {pauseMutation.isPending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Pause className="h-4 w-4" />
                )}
              </Button>
            )}
            {pipeline.status === "paused" && (
              <Button variant="outline" size="sm" onClick={handleResume} disabled={resumeMutation.isPending}>
                {resumeMutation.isPending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Play className="h-4 w-4" />
                )}
              </Button>
            )}
            {(pipeline.status === "running" || pipeline.status === "paused") && (
              <Button variant="destructive" size="sm" onClick={handleCancel} disabled={cancelMutation.isPending}>
                {cancelMutation.isPending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <XCircle className="h-4 w-4" />
                )}
              </Button>
            )}
          </div>
        </div>

        {/* Quick Stats */}
        <div className="flex items-center gap-6 text-sm">
          <div className="flex items-center gap-2">
            <Clock className="h-4 w-4 text-muted-foreground" />
            <span className="text-white font-medium">
              {summary.phases_completed} / {summary.phases_total}
            </span>
            <span className="text-muted-foreground">phases</span>
          </div>
          {summary.duration_seconds > 0 && (
            <div className="flex items-center gap-2">
              <span className="text-muted-foreground">Duration:</span>
              <span className="text-white font-medium">{formatDuration(summary.duration_seconds)}</span>
            </div>
          )}
          {summary.cost_usd > 0 && (
            <div className="flex items-center gap-2">
              <DollarSign className="h-4 w-4 text-muted-foreground" />
              <span className="text-white font-medium">${formatDecimal(summary.cost_usd, 2, "0.00")}</span>
            </div>
          )}
        </div>
      </div>

      {/* Main Content */}
      <div className="flex-1 overflow-hidden">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 h-full p-8">
          {/* Left: Workflow Graph */}
          <div className="lg:col-span-1">
            <Card className="home-card home-ring-soft rounded-2xl border border-white/10 bg-black/30 h-full flex flex-col">
              <CardHeader className="border-b border-white/10">
                <CardTitle className="text-lg">Workflow Phases</CardTitle>
                <CardDescription>Visual execution flow with retry tracking</CardDescription>
              </CardHeader>
              <CardContent className="p-4 flex-1 overflow-hidden">
                <WorkflowGraphFlow
                  phases={pipeline.phases}
                  visitedPhases={pipeline.visited_phases || []}
                  currentPhase={pipeline.current_phase}
                  workflowDefinition={workflowDefinition}
                  onPhaseClick={setSelectedPhase}
                />
              </CardContent>
            </Card>
          </div>

          {/* Right: Tabs */}
          <div className="lg:col-span-2 overflow-y-auto">
            <div className="space-y-6">
              {/* Approval Card (if awaiting approval) */}
              {awaitingPhase && requestId && (
                <ApprovalCard
                  requestId={requestId}
                  phase={awaitingPhase}
                  totalCostSoFar={summary.cost_usd}
                  totalDuration={summary.duration_seconds}
                />
              )}

              {/* Tabs */}
              <Card className="home-card home-ring-soft rounded-2xl border border-white/10 bg-black/30">
                <Tabs defaultValue="overview" className="w-full">
                  <CardHeader className="border-b border-white/10">
                    <TabsList className="grid w-full grid-cols-5">
                      <TabsTrigger value="overview">Overview</TabsTrigger>
                      <TabsTrigger value="artifacts">Artifacts</TabsTrigger>
                      <TabsTrigger value="logs">Logs</TabsTrigger>
                      <TabsTrigger value="diff">Diff</TabsTrigger>
                      <TabsTrigger value="metrics">Metrics</TabsTrigger>
                    </TabsList>
                  </CardHeader>

                  <CardContent className="p-6">

                    {/* Overview Tab */}
                    <TabsContent value="overview" className="space-y-4">
                      <div>
                        <h3 className="text-lg font-semibold text-white mb-2">Pipeline Information</h3>
                        <dl className="grid grid-cols-2 gap-4 text-sm">
                          <div>
                            <dt className="text-muted-foreground">Workflow</dt>
                            <dd className="text-white font-medium">{pipeline.workflow_template}</dd>
                          </div>
                          <div>
                            <dt className="text-muted-foreground">Validation Mode</dt>
                            <dd className="text-white font-medium">{pipeline.validation_mode}</dd>
                          </div>
                          <div>
                            <dt className="text-muted-foreground">Repository</dt>
                            <dd className="text-white font-medium font-mono text-xs truncate">
                              {pipeline.project_repository}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-muted-foreground">Branch</dt>
                            <dd className="text-white font-medium font-mono">{pipeline.project_branch}</dd>
                          </div>
                          <div>
                            <dt className="text-muted-foreground">Request ID</dt>
                            <dd className="text-white font-medium font-mono text-xs">{pipeline.request_id}</dd>
                          </div>
                          <div>
                            <dt className="text-muted-foreground">Created</dt>
                            <dd className="text-white font-medium">
                              {new Date(pipeline.created_at).toLocaleString()}
                            </dd>
                          </div>
                        </dl>
                      </div>

                      {selectedPhase && (
                        <div className="mt-6 p-4 rounded-lg bg-black/30 border border-white/10">
                          <h3 className="text-lg font-semibold text-white mb-2">Selected Phase: {selectedPhase.name}</h3>
                          {selectedPhase.description && (
                            <p className="text-sm text-muted-foreground mb-3">{selectedPhase.description}</p>
                          )}
                          <div className="space-y-2">
                            <div className="flex items-center justify-between text-sm">
                              <span className="text-muted-foreground">Status:</span>
                              <Badge variant="outline">{selectedPhase.status}</Badge>
                            </div>
                            {selectedPhase.artifacts && selectedPhase.artifacts.length > 0 && (
                              <div className="text-sm">
                                <span className="text-muted-foreground">Artifacts: </span>
                                <span className="text-white">{selectedPhase.artifacts.length}</span>
                              </div>
                            )}
                          </div>
                        </div>
                      )}
                    </TabsContent>

                    {/* Artifacts Tab */}
                    <TabsContent value="artifacts">
                      {artifactsData && artifactsData.artifacts.length > 0 ? (
                        <div className="space-y-2">
                          {artifactsData.artifacts.map((artifact, index) => (
                            <div
                              key={index}
                              className="p-3 rounded-lg bg-black/30 border border-white/10 hover:border-white/20 transition-colors"
                            >
                              <p className="text-sm font-mono text-white">{artifact.path}</p>
                              {artifact.type && (
                                <p className="text-xs text-muted-foreground mt-1">Type: {artifact.type}</p>
                              )}
                            </div>
                          ))}
                        </div>
                      ) : (
                        <div className="text-center py-12">
                          <p className="text-muted-foreground">No artifacts generated yet</p>
                        </div>
                      )}
                    </TabsContent>

                    {/* Logs Tab */}
                    <TabsContent value="logs">
                      <RunLogViewer events={normalizedRunLogEvents} fillHeight className="min-h-[400px]" />
                    </TabsContent>

                    {/* Diff Tab */}
                    <TabsContent value="diff">
                      {diffData && diffData.diff ? (
                        <div className="rounded-lg bg-black/50 border border-white/10 p-4 font-mono text-sm overflow-x-auto whitespace-pre">
                          {diffData.diff}
                        </div>
                      ) : (
                        <div className="text-center py-12">
                          <p className="text-muted-foreground">No code changes yet</p>
                        </div>
                      )}
                    </TabsContent>

                    {/* Metrics Tab */}
                    <TabsContent value="metrics">
                      {metricsData ? (
                        <div className="space-y-6">
                          <div className="grid grid-cols-3 gap-4">
                            <Card>
                              <CardHeader className="pb-3">
                                <CardDescription>AI Cost</CardDescription>
                                <CardTitle className="text-3xl">
                                  ${formatDecimal(metricsData.ai_cost_usd, 2, "0.00")}
                                </CardTitle>
                              </CardHeader>
                            </Card>
                            <Card>
                              <CardHeader className="pb-3">
                                <CardDescription>Human Equivalent</CardDescription>
                                <CardTitle className="text-3xl">
                                  ${formatDecimal(metricsData.human_cost_equivalent_usd, 0, "0")}
                                </CardTitle>
                              </CardHeader>
                            </Card>
                            <Card>
                              <CardHeader className="pb-3">
                                <CardDescription>ROI Ratio</CardDescription>
                                <CardTitle className="text-3xl">
                                  {formatDecimal(metricsData.roi_ratio, 1, "0.0")}x
                                </CardTitle>
                              </CardHeader>
                            </Card>
                          </div>

                          <div>
                            <h3 className="text-lg font-semibold text-white mb-3">Cost by Phase</h3>
                            <div className="space-y-2">
                              {metricsData.phases.map((phase, index) => (
                                <div
                                  key={index}
                                  className="flex items-center justify-between p-3 rounded-lg bg-black/30 border border-white/10"
                                >
                                  <span className="text-white font-medium">{phase.phase}</span>
                                  <div className="flex items-center gap-4 text-sm">
                                    <span className="text-muted-foreground">
                                      {formatDuration(phase.duration_seconds)}
                                    </span>
                                    <span className="text-white font-medium">
                                      ${formatDecimal(phase.ai_cost_usd, 3, "0.000")}
                                    </span>
                                  </div>
                                </div>
                              ))}
                            </div>
                          </div>
                        </div>
                      ) : (
                        <div className="text-center py-12">
                          <p className="text-muted-foreground">Metrics not available yet</p>
                        </div>
                      )}
                    </TabsContent>
                  </CardContent>
                </Tabs>
              </Card>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
