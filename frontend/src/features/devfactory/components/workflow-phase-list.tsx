/**
 * Workflow Phase List Component
 *
 * Displays a vertical list of workflow phases with status indicators.
 */

import { CheckCircle2, Loader2, Circle, XCircle, AlertCircle, Clock } from "lucide-react";
import { cn } from "@/lib/cn";
import type { Phase } from "../types";

interface WorkflowPhaseListProps {
  phases: Phase[];
  currentPhaseId?: string | null;
  onPhaseClick?: (phase: Phase) => void;
}

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return `${hours}h ${minutes}m`;
}

function getPhaseIcon(status: string, isActive: boolean) {
  if (status === "completed") {
    return <CheckCircle2 className="h-5 w-5 text-emerald-500" />;
  }
  if (status === "running") {
    return <Loader2 className="h-5 w-5 text-blue-500 animate-spin" />;
  }
  if (status === "failed") {
    return <XCircle className="h-5 w-5 text-red-500" />;
  }
  if (status === "awaiting_approval") {
    return <AlertCircle className="h-5 w-5 text-yellow-500 animate-pulse" />;
  }
  if (status === "skipped") {
    return <Circle className="h-5 w-5 text-gray-500" />;
  }
  // pending
  return <Circle className={cn("h-5 w-5", isActive ? "text-blue-400" : "text-gray-600")} />;
}

function getPhaseStatusText(status: string): string {
  return status.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function WorkflowPhaseList({ phases, currentPhaseId, onPhaseClick }: WorkflowPhaseListProps) {
  return (
    <div className="space-y-3">
      {phases.map((phase, index) => {
        const isActive = phase.id === currentPhaseId;
        const isCompleted = phase.status === "completed";
        const isFailed = phase.status === "failed";
        const isRunning = phase.status === "running";
        const isAwaiting = phase.status === "awaiting_approval";

        const duration =
          phase.started_at && phase.completed_at
            ? Math.floor(
                (new Date(phase.completed_at).getTime() - new Date(phase.started_at).getTime()) / 1000
              )
            : 0;

        return (
          <div key={phase.id} className="relative">
            {/* Connecting Line */}
            {index < phases.length - 1 && (
              <div
                className={cn(
                  "absolute left-[18px] top-10 bottom-0 w-0.5",
                  isCompleted ? "bg-emerald-500/30" : "bg-gray-700"
                )}
              />
            )}

            {/* Phase Card */}
            <button
              onClick={() => onPhaseClick?.(phase)}
              className={cn(
                "relative w-full text-left rounded-lg border transition-all",
                "hover:border-white/30 hover:bg-white/5",
                isActive && "border-blue-500/50 bg-blue-500/10",
                isCompleted && "border-emerald-500/30 bg-emerald-500/5",
                isFailed && "border-red-500/30 bg-red-500/5",
                isAwaiting && "border-yellow-500/30 bg-yellow-500/5",
                !isActive && !isCompleted && !isFailed && !isAwaiting && "border-white/10 bg-black/20",
                "p-4"
              )}
            >
              <div className="flex items-start gap-3">
                {/* Icon */}
                <div className="mt-0.5">{getPhaseIcon(phase.status, isActive)}</div>

                {/* Content */}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <h4 className={cn("font-medium", isActive || isRunning ? "text-white" : "text-gray-300")}>
                      {phase.name}
                    </h4>
                    <span
                      className={cn(
                        "text-xs px-2 py-0.5 rounded-full border",
                        isCompleted && "bg-emerald-500/15 text-emerald-500 border-emerald-500/30",
                        isRunning && "bg-blue-500/15 text-blue-500 border-blue-500/30",
                        isFailed && "bg-red-500/15 text-red-500 border-red-500/30",
                        isAwaiting && "bg-yellow-500/15 text-yellow-500 border-yellow-500/30",
                        !isCompleted &&
                          !isRunning &&
                          !isFailed &&
                          !isAwaiting &&
                          "bg-gray-500/15 text-gray-400 border-gray-500/30"
                      )}
                    >
                      {getPhaseStatusText(phase.status)}
                    </span>
                  </div>

                  {phase.description && (
                    <p className="text-sm text-muted-foreground mb-2 line-clamp-1">{phase.description}</p>
                  )}

                  {/* Metadata */}
                  <div className="flex items-center gap-4 text-xs text-muted-foreground">
                    {duration > 0 && (
                      <span className="flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {formatDuration(duration)}
                      </span>
                    )}

                    {phase.metrics?.ai_cost_usd && phase.metrics.ai_cost_usd > 0 && (
                      <span>${phase.metrics.ai_cost_usd.toFixed(3)}</span>
                    )}

                    {phase.artifacts && phase.artifacts.length > 0 && (
                      <span>{phase.artifacts.length} artifacts</span>
                    )}

                    {phase.requires_approval && (
                      <span className="text-yellow-500">Requires Approval</span>
                    )}
                  </div>

                  {/* Error Message */}
                  {phase.error && (
                    <div className="mt-2 rounded-md bg-red-500/10 border border-red-500/30 px-3 py-2">
                      <p className="text-sm text-red-400">{phase.error}</p>
                    </div>
                  )}
                </div>
              </div>
            </button>
          </div>
        );
      })}
    </div>
  );
}
