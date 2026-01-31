/**
 * Pipelines List Page
 *
 * Main page for viewing all DevFactory pipelines with filters and create action.
 */

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus, Filter, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { usePipelines } from "../hooks/use-devfactory";
import { PipelinesTable } from "../components/pipelines-table";
import { CreatePipelineDialog } from "../components/create-pipeline-dialog";
import { useWorkspace } from "@/features/workspaces/workspace-context";

export default function PipelinesPage() {
  const navigate = useNavigate();
  const { activeWorkspace } = useWorkspace();
  const [createDialogOpen, setCreateDialogOpen] = useState(false);
  const [statusFilter, setStatusFilter] = useState<string | undefined>(undefined);
  const [workflowFilter, setWorkflowFilter] = useState<string | undefined>(undefined);

  const { data: pipelinesData, isLoading, refetch } = usePipelines({
    status: statusFilter,
    workflow_template: workflowFilter,
    workspace_uid: activeWorkspace?.uid // Filter by active workspace
  });

  const pipelines = pipelinesData?.pipelines || [];
  const total = pipelinesData?.total || 0;

  // Calculate stats
  const runningCount = pipelines.filter((p) => p.status === "running").length;
  const awaitingApprovalCount = pipelines.filter((p) => p.summary.awaiting_approval).length;
  const completedCount = pipelines.filter((p) => p.status === "completed").length;
  const failedCount = pipelines.filter((p) => p.status === "failed").length;

  const handleCreateSuccess = (requestId: string) => {
    navigate(`/app/dev-factory/sessions/${requestId}`);
  };

  return (
    <div className="flex h-full flex-col">
      {/* Page Header */}
      <div className="sticky top-0 z-10 border-b border-white/10 bg-black/50 backdrop-blur-sm px-8 py-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-white">DevFactory</h1>
            <p className="text-muted-foreground mt-1">Multi-agent software development pipelines</p>
          </div>
          <div className="flex items-center gap-3">
            <Button variant="outline" size="sm" onClick={() => refetch()}>
              <RefreshCw className="h-4 w-4 mr-2" />
              Refresh
            </Button>
            <Button onClick={() => setCreateDialogOpen(true)}>
              <Plus className="h-4 w-4 mr-2" />
              Create Pipeline
            </Button>
          </div>
        </div>

        {/* Stats Bar */}
        <div className="flex items-center gap-3 mt-6">
          <Badge variant="outline" className="rounded-full">
            Total: {total}
          </Badge>
          {runningCount > 0 && (
            <Badge className="rounded-full bg-blue-500/15 text-blue-500 border-blue-500/30">
              Running: {runningCount}
            </Badge>
          )}
          {awaitingApprovalCount > 0 && (
            <Badge className="rounded-full bg-yellow-500/15 text-yellow-500 border-yellow-500/30">
              Awaiting Approval: {awaitingApprovalCount}
            </Badge>
          )}
          {completedCount > 0 && (
            <Badge className="rounded-full bg-emerald-500/15 text-emerald-500 border-emerald-500/30">
              Completed: {completedCount}
            </Badge>
          )}
          {failedCount > 0 && (
            <Badge className="rounded-full bg-red-500/15 text-red-500 border-red-500/30">
              Failed: {failedCount}
            </Badge>
          )}
        </div>
      </div>

      {/* Main Content */}
      <div className="flex-1 overflow-auto px-8 py-6">
        <div className="max-w-7xl mx-auto">
          {/* Filters */}
          <Card className="home-card home-ring-soft rounded-2xl border border-white/10 bg-black/30 mb-6">
            <CardHeader className="border-b border-white/10">
              <CardTitle className="flex items-center gap-2 text-lg">
                <Filter className="h-5 w-5" />
                Filters
              </CardTitle>
              <CardDescription>Filter pipelines by status and workflow template</CardDescription>
            </CardHeader>
            <CardContent className="p-6">
              <div className="flex items-center gap-4">
                <div className="flex-1">
                  <Select value={statusFilter || "all"} onValueChange={(v) => setStatusFilter(v === "all" ? undefined : v)}>
                    <SelectTrigger>
                      <SelectValue placeholder="All statuses" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="all">All Statuses</SelectItem>
                      <SelectItem value="running">Running</SelectItem>
                      <SelectItem value="completed">Completed</SelectItem>
                      <SelectItem value="failed">Failed</SelectItem>
                      <SelectItem value="paused">Paused</SelectItem>
                      <SelectItem value="awaiting_approval">Awaiting Approval</SelectItem>
                      <SelectItem value="cancelled">Cancelled</SelectItem>
                    </SelectContent>
                  </Select>
                </div>

                <div className="flex-1">
                  <Select
                    value={workflowFilter || "all"}
                    onValueChange={(v) => setWorkflowFilter(v === "all" ? undefined : v)}
                  >
                    <SelectTrigger>
                      <SelectValue placeholder="All workflows" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="all">All Workflows</SelectItem>
                      <SelectItem value="feature-simple">feature-simple</SelectItem>
                      <SelectItem value="bugfix">bugfix</SelectItem>
                    </SelectContent>
                  </Select>
                </div>

                {(statusFilter || workflowFilter) && (
                  <Button
                    variant="outline"
                    onClick={() => {
                      setStatusFilter(undefined);
                      setWorkflowFilter(undefined);
                    }}
                  >
                    Clear Filters
                  </Button>
                )}
              </div>
            </CardContent>
          </Card>

          {/* Pipelines List */}
          <Card className="home-card home-ring-soft rounded-2xl border border-white/10 bg-black/30">
            <CardHeader className="border-b border-white/10">
              <CardTitle className="text-lg">Pipelines</CardTitle>
              <CardDescription>Browse and manage your DevFactory pipelines</CardDescription>
            </CardHeader>
            <CardContent className="p-6">
              <PipelinesTable pipelines={pipelines} isLoading={isLoading} />
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Create Dialog */}
      <CreatePipelineDialog
        open={createDialogOpen}
        onOpenChange={setCreateDialogOpen}
        onSuccess={handleCreateSuccess}
      />
    </div>
  );
}
