/**
 * Pipelines Table Component
 *
 * Displays a table of DevFactory pipelines with status, progress, and actions.
 */

import { useNavigate } from "react-router-dom";
import { formatDistanceToNow } from "date-fns";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { Clock, DollarSign, AlertCircle, CheckCircle2, Loader2, Pause, XCircle, Ban } from "lucide-react";
import { cn } from "@/lib/cn";
import type { PipelineListItem } from "../types";

interface PipelinesTableProps {
  pipelines: PipelineListItem[];
  isLoading?: boolean;
}

function statusTone(status: string) {
  if (status === "completed") {
    return "bg-emerald-500/15 text-emerald-500 border-emerald-500/30";
  }
  if (status === "running") {
    return "bg-blue-500/15 text-blue-500 border-blue-500/30";
  }
  if (status === "awaiting_approval") {
    return "bg-yellow-500/15 text-yellow-500 border-yellow-500/30";
  }
  if (status === "paused") {
    return "bg-orange-500/15 text-orange-500 border-orange-500/30";
  }
  if (status === "failed") {
    return "bg-red-500/15 text-red-500 border-red-500/30";
  }
  if (status === "cancelled") {
    return "bg-gray-500/15 text-gray-500 border-gray-500/30";
  }
  return "bg-muted/70 text-muted-foreground border-muted";
}

function statusIcon(status: string) {
  if (status === "completed") return <CheckCircle2 className="h-3.5 w-3.5" />;
  if (status === "running") return <Loader2 className="h-3.5 w-3.5 animate-spin" />;
  if (status === "awaiting_approval") return <AlertCircle className="h-3.5 w-3.5" />;
  if (status === "paused") return <Pause className="h-3.5 w-3.5" />;
  if (status === "failed") return <XCircle className="h-3.5 w-3.5" />;
  if (status === "cancelled") return <Ban className="h-3.5 w-3.5" />;
  return null;
}

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
  return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m`;
}

export function PipelinesTable({ pipelines, isLoading }: PipelinesTableProps) {
  const navigate = useNavigate();

  if (isLoading) {
    return (
      <div className="space-y-3">
        {[1, 2, 3, 4, 5].map((i) => (
          <Skeleton key={i} className="h-24 w-full rounded-lg" />
        ))}
      </div>
    );
  }

  if (pipelines.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-16 text-center">
        <div className="rounded-full bg-muted/30 p-6 mb-4">
          <AlertCircle className="h-10 w-10 text-muted-foreground" />
        </div>
        <h3 className="text-lg font-semibold text-white mb-2">No pipelines yet</h3>
        <p className="text-sm text-muted-foreground max-w-md mb-6">
          Create your first DevFactory pipeline to automate software development tasks with AI agents.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {pipelines.map((pipeline) => (
        <div
          key={pipeline.request_id}
          onClick={() => navigate(`/app/dev-factory/sessions/${pipeline.request_id}`)}
          className={cn(
            "group relative rounded-lg border border-white/10 bg-black/30",
            "hover:bg-black/50 hover:border-white/20 transition-all duration-200 cursor-pointer",
            "p-5"
          )}
        >
          <div className="flex items-start justify-between gap-4">
            {/* Left: Main Info */}
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-3 mb-2">
                <Badge className={cn("rounded-full border gap-1.5", statusTone(pipeline.status))}>
                  {statusIcon(pipeline.status)}
                  <span className="capitalize">{pipeline.status.replace(/_/g, " ")}</span>
                </Badge>

                <Badge variant="outline" className="rounded-full">
                  {pipeline.workflow_template}
                </Badge>

                {pipeline.summary.awaiting_approval && (
                  <Badge className="rounded-full bg-yellow-500/15 text-yellow-500 border-yellow-500/30 gap-1.5">
                    <AlertCircle className="h-3 w-3" />
                    Approval Required
                  </Badge>
                )}
              </div>

              <h3 className="text-base font-medium text-white mb-1 truncate" title={pipeline.prompt}>
                {pipeline.prompt}
              </h3>

              <div className="flex items-center gap-4 text-sm text-muted-foreground">
                <span className="flex items-center gap-1.5">
                  <Clock className="h-3.5 w-3.5" />
                  {formatDistanceToNow(new Date(pipeline.created_at), { addSuffix: true })}
                </span>

                <span>
                  {pipeline.summary.phases_completed} / {pipeline.summary.phases_total} phases
                </span>

                {pipeline.summary.duration_seconds > 0 && (
                  <span>{formatDuration(pipeline.summary.duration_seconds)}</span>
                )}

                {pipeline.summary.cost_usd > 0 && (
                  <span className="flex items-center gap-1">
                    <DollarSign className="h-3.5 w-3.5" />
                    {pipeline.summary.cost_usd.toFixed(2)}
                  </span>
                )}
              </div>
            </div>

            {/* Right: Progress & Actions */}
            <div className="flex flex-col items-end gap-2">
              {/* Progress Bar */}
              <div className="flex items-center gap-2 min-w-[120px]">
                <div className="flex-1 h-2 bg-muted/30 rounded-full overflow-hidden">
                  <div
                    className={cn(
                      "h-full transition-all duration-500",
                      pipeline.status === "completed"
                        ? "bg-emerald-500"
                        : pipeline.status === "failed"
                        ? "bg-red-500"
                        : "bg-blue-500"
                    )}
                    style={{
                      width: `${pipeline.summary.phases_total > 0 ? (pipeline.summary.phases_completed / pipeline.summary.phases_total) * 100 : 0}%`
                    }}
                  />
                </div>
                <span className="text-xs text-muted-foreground tabular-nums">
                  {pipeline.summary.phases_total > 0 ? Math.round((pipeline.summary.phases_completed / pipeline.summary.phases_total) * 100) : 0}%
                </span>
              </div>

              {/* Action Button */}
              <Button
                variant="outline"
                size="sm"
                className="opacity-0 group-hover:opacity-100 transition-opacity"
                onClick={(e) => {
                  e.stopPropagation();
                  navigate(`/app/dev-factory/sessions/${pipeline.request_id}`);
                }}
              >
                View Details
              </Button>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
