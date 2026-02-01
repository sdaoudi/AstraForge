/**
 * Approval Card Component
 *
 * Displays approval/reject interface for phases awaiting human validation.
 */

import { useState } from "react";
import { toast } from "sonner";
import { AlertCircle, CheckCircle, XCircle, Clock, DollarSign, Loader2 } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { useApprovePhase } from "../hooks/use-devfactory";
import type { Phase } from "../types";
import { getErrorMessage } from "../utils/get-error-message";

interface ApprovalCardProps {
  requestId: string;
  phase: Phase;
  totalCostSoFar: number;
  totalDuration: number;
}

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds} seconds`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} minutes`;
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return `${hours}h ${minutes}m`;
}

export function ApprovalCard({ requestId, phase, totalCostSoFar, totalDuration }: ApprovalCardProps) {
  const [feedback, setFeedback] = useState("");
  const [showFeedback, setShowFeedback] = useState(false);
  const approveMutation = useApprovePhase();

  const handleApprove = async () => {
    try {
      await approveMutation.mutateAsync({
        requestId,
        phaseId: phase.id,
        decision: {
          action: "approve",
          feedback: feedback || undefined
        }
      });
      toast.success("Phase approved", {
        description: "Pipeline will continue execution"
      });
      setFeedback("");
      setShowFeedback(false);
    } catch (error: unknown) {
      toast.error("Failed to approve phase", {
        description: getErrorMessage(error)
      });
    }
  };

  const handleReject = async () => {
    if (!feedback.trim()) {
      toast.error("Feedback required", {
        description: "Please provide feedback explaining why you're rejecting this phase"
      });
      return;
    }

    try {
      await approveMutation.mutateAsync({
        requestId,
        phaseId: phase.id,
        decision: {
          action: "reject",
          feedback
        }
      });
      toast.success("Phase rejected", {
        description: "The phase will be retried with your feedback"
      });
      setFeedback("");
      setShowFeedback(false);
    } catch (error: unknown) {
      toast.error("Failed to reject phase", {
        description: getErrorMessage(error)
      });
    }
  };

  return (
    <Card className="border-yellow-500/30 bg-yellow-500/5">
      <CardHeader className="border-b border-yellow-500/30">
        <div className="flex items-start gap-3">
          <div className="rounded-full bg-yellow-500/20 p-2">
            <AlertCircle className="h-6 w-6 text-yellow-500" />
          </div>
          <div className="flex-1">
            <CardTitle className="text-xl">Approval Required</CardTitle>
            <CardDescription className="mt-1">
              Phase <span className="font-medium text-white">{phase.name}</span> needs your approval to continue
            </CardDescription>
          </div>
        </div>
      </CardHeader>

      <CardContent className="p-6 space-y-6">
        {/* Phase Info */}
        <div>
          <h4 className="font-medium text-white mb-2">{phase.name}</h4>
          {phase.description && <p className="text-sm text-muted-foreground mb-3">{phase.description}</p>}

          <div className="flex items-center gap-4 text-sm">
            <Badge variant="outline" className="rounded-full">
              Phase: {phase.id}
            </Badge>
            {phase.artifacts && phase.artifacts.length > 0 && (
              <Badge variant="outline" className="rounded-full">
                {phase.artifacts.length} artifacts generated
              </Badge>
            )}
          </div>
        </div>

        {/* Metrics Summary */}
        <div className="grid grid-cols-2 gap-4 p-4 rounded-lg bg-black/30 border border-white/10">
          <div>
            <div className="flex items-center gap-2 text-sm text-muted-foreground mb-1">
              <DollarSign className="h-4 w-4" />
              <span>Cost So Far</span>
            </div>
            <p className="text-2xl font-semibold text-white">${totalCostSoFar.toFixed(2)}</p>
          </div>
          <div>
            <div className="flex items-center gap-2 text-sm text-muted-foreground mb-1">
              <Clock className="h-4 w-4" />
              <span>Duration</span>
            </div>
            <p className="text-2xl font-semibold text-white">{formatDuration(totalDuration)}</p>
          </div>
        </div>

        {/* Artifacts Preview */}
        {phase.artifacts && phase.artifacts.length > 0 && (
          <div>
            <Label className="text-sm font-medium mb-2 block">Generated Artifacts</Label>
            <div className="space-y-1 max-h-32 overflow-y-auto">
              {phase.artifacts.map((artifact, index) => (
                <div
                  key={index}
                  className="text-sm text-muted-foreground font-mono bg-black/30 px-3 py-2 rounded-md"
                >
                  {artifact.path}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Feedback Textarea (optional unless rejecting) */}
        {(showFeedback || feedback) && (
          <div>
            <Label htmlFor="feedback" className="text-sm font-medium mb-2 block">
              Feedback {showFeedback && <span className="text-red-400">*</span>}
            </Label>
            <Textarea
              id="feedback"
              value={feedback}
              onChange={(e) => setFeedback(e.target.value)}
              placeholder="Provide feedback for the agent..."
              rows={4}
              className="resize-none"
            />
            {showFeedback && (
              <p className="text-xs text-muted-foreground mt-1">
                Feedback is required when rejecting a phase
              </p>
            )}
          </div>
        )}

        {/* Action Buttons */}
        <div className="flex items-center gap-3 pt-2">
          <Button
            onClick={handleApprove}
            disabled={approveMutation.isPending}
            className="flex-1 bg-emerald-500 hover:bg-emerald-600 text-white"
          >
            {approveMutation.isPending ? (
              <Loader2 className="h-4 w-4 mr-2 animate-spin" />
            ) : (
              <CheckCircle className="h-4 w-4 mr-2" />
            )}
            Approve & Continue
          </Button>

          <Button
            variant="destructive"
            onClick={() => {
              if (showFeedback) {
                handleReject();
              } else {
                setShowFeedback(true);
              }
            }}
            disabled={approveMutation.isPending}
            className="flex-1"
          >
            {approveMutation.isPending ? (
              <Loader2 className="h-4 w-4 mr-2 animate-spin" />
            ) : (
              <XCircle className="h-4 w-4 mr-2" />
            )}
            {showFeedback ? "Submit Rejection" : "Reject"}
          </Button>

          {!showFeedback && !feedback && (
            <Button variant="outline" onClick={() => setShowFeedback(true)}>
              Add Feedback
            </Button>
          )}

          {showFeedback && (
            <Button
              variant="ghost"
              onClick={() => {
                setShowFeedback(false);
                setFeedback("");
              }}
            >
              Cancel
            </Button>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
