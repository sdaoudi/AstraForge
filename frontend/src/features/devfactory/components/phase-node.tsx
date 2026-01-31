/**
 * Custom React Flow Node for Pipeline Phases
 *
 * Displays phase status, execution count, metrics, and interactive elements.
 */

import { memo } from "react";
import { Handle, Position, NodeProps } from "@xyflow/react";
import {
  CheckCircle2,
  Loader2,
  AlertCircle,
  XCircle,
  Clock,
  DollarSign,
  FileText,
} from "lucide-react";
import { cn } from "@/lib/cn";
import { Phase, PhaseStatus } from "../types";

interface PhaseNodeData {
  phase: Phase;
  executionCount: number;
  isCurrent: boolean;
  onPhaseClick?: (phase: Phase) => void;
}

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return `${hours}h ${minutes}m`;
}

function getStatusIcon(status: PhaseStatus) {
  switch (status) {
    case "completed":
      return <CheckCircle2 className="h-4 w-4" />;
    case "running":
      return <Loader2 className="h-4 w-4 animate-spin" />;
    case "failed":
      return <XCircle className="h-4 w-4" />;
    case "awaiting_approval":
      return <AlertCircle className="h-4 w-4" />;
    case "pending":
      return <Clock className="h-4 w-4" />;
    default:
      return null;
  }
}

function getStatusColors(status: PhaseStatus) {
  switch (status) {
    case "completed":
      return {
        bg: "bg-emerald-500/10",
        border: "border-emerald-500/30",
        text: "text-emerald-500",
        icon: "text-emerald-500",
      };
    case "running":
      return {
        bg: "bg-blue-500/10",
        border: "border-blue-500/30",
        text: "text-blue-500",
        icon: "text-blue-500",
      };
    case "failed":
      return {
        bg: "bg-red-500/10",
        border: "border-red-500/30",
        text: "text-red-500",
        icon: "text-red-500",
      };
    case "awaiting_approval":
      return {
        bg: "bg-yellow-500/10",
        border: "border-yellow-500/30",
        text: "text-yellow-500",
        icon: "text-yellow-500",
      };
    case "skipped":
      return {
        bg: "bg-gray-500/10",
        border: "border-gray-500/30",
        text: "text-gray-500",
        icon: "text-gray-500",
      };
    case "pending":
    default:
      return {
        bg: "bg-gray-500/5",
        border: "border-gray-500/20",
        text: "text-gray-400",
        icon: "text-gray-400",
      };
  }
}

export const PhaseNode = memo(({ data }: NodeProps) => {
  const { phase, executionCount, isCurrent, onPhaseClick } = data as unknown as PhaseNodeData;
  const colors = getStatusColors(phase.status);

  const handleClick = () => {
    if (onPhaseClick) {
      onPhaseClick(phase);
    }
  };

  // Calculate duration if available
  let duration: number | null = null;
  if (phase.started_at && phase.completed_at) {
    duration = Math.floor(
      (new Date(phase.completed_at).getTime() - new Date(phase.started_at).getTime()) / 1000
    );
  }

  return (
    <>
      {/* Top handle for incoming connections */}
      <Handle
        type="target"
        position={Position.Top}
        className="!bg-gray-500 !border-gray-400"
      />

      {/* Left handle for retry/failure loop connections */}
      <Handle
        type="target"
        position={Position.Left}
        id="target-left"
        className="!bg-red-500 !border-red-400 !opacity-0"
      />

      <div
        className={cn(
          "relative px-4 py-3 rounded-lg border-2 bg-black/80 backdrop-blur-sm",
          "min-w-[240px] cursor-pointer transition-all hover:scale-105",
          colors.border,
          colors.bg,
          isCurrent && "ring-2 ring-white/50 animate-pulse"
        )}
        onClick={handleClick}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-2 mb-2">
          <div className="flex items-center gap-2 flex-1 min-w-0">
            <div className={colors.icon}>{getStatusIcon(phase.status)}</div>
            <h3 className="font-semibold text-white text-sm truncate">{phase.name}</h3>
          </div>

          {/* Retry badge */}
          {executionCount > 0 && (
            <div className="flex-shrink-0 flex items-center justify-center w-6 h-6 rounded-full bg-red-500 text-white text-xs font-bold">
              {executionCount + 1}
            </div>
          )}
        </div>

        {/* Status badge */}
        <div className="mb-2">
          <span
            className={cn(
              "inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium",
              colors.text,
              colors.bg,
              colors.border,
              "border"
            )}
          >
            {phase.status.replace(/_/g, " ")}
          </span>
        </div>

        {/* Metrics */}
        {(duration !== null || phase.metrics?.ai_cost_usd || phase.artifacts?.length) && (
          <div className="flex flex-wrap items-center gap-3 text-xs text-gray-400">
            {duration !== null && (
              <div className="flex items-center gap-1">
                <Clock className="h-3 w-3" />
                <span>{formatDuration(duration)}</span>
              </div>
            )}

            {phase.metrics?.ai_cost_usd !== undefined && phase.metrics.ai_cost_usd > 0 && (
              <div className="flex items-center gap-1">
                <DollarSign className="h-3 w-3" />
                <span>${phase.metrics.ai_cost_usd.toFixed(3)}</span>
              </div>
            )}

            {phase.artifacts && phase.artifacts.length > 0 && (
              <div className="flex items-center gap-1">
                <FileText className="h-3 w-3" />
                <span>{phase.artifacts.length}</span>
              </div>
            )}
          </div>
        )}

        {/* Error indicator */}
        {phase.error && (
          <div className="mt-2 text-xs text-red-400 truncate" title={phase.error}>
            Error: {phase.error}
          </div>
        )}
      </div>

      {/* Bottom handle for outgoing connections */}
      <Handle
        type="source"
        position={Position.Bottom}
        className="!bg-gray-500 !border-gray-400"
      />

      {/* Right handle for retry/failure loop connections */}
      <Handle
        type="source"
        position={Position.Right}
        id="source-right"
        className="!bg-red-500 !border-red-400 !opacity-0"
      />
    </>
  );
});

PhaseNode.displayName = "PhaseNode";
