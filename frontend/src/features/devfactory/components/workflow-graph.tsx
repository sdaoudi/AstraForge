import { useMemo, useState } from "react";
import { Phase, PhaseStatus, WorkflowDefinition, WorkflowStep } from "../types";
import { Clock, DollarSign, AlertCircle, FileText, XCircle } from "lucide-react";
import { cn } from "@/lib/cn";

interface WorkflowNode {
  id: string;
  name: string;
  status: PhaseStatus;
  executionIndex: number;
  phase: Phase;
  x: number;
  y: number;
}

interface WorkflowEdge {
  from: string;
  to: string;
  type: "success" | "failure" | "pending";
}

interface WorkflowGraphProps {
  phases: Phase[];
  visitedPhases: string[];
  currentPhase: string | null;
  workflowDefinition?: WorkflowDefinition | null;
  onPhaseClick?: (phase: Phase) => void;
}

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return `${hours}h ${minutes}m`;
}

export function WorkflowGraph({
  phases,
  visitedPhases,
  currentPhase,
  workflowDefinition,
  onPhaseClick,
}: WorkflowGraphProps) {
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);

  const { nodes, edges } = useMemo(() => {
    if (!workflowDefinition?.steps) {
      console.log("No workflow definition steps found");
      console.log("workflowDefinition:", workflowDefinition);
      console.log("phases:", phases);

      // Fallback: if we have phases but no workflow definition, create a simple linear flow
      if (phases.length > 0) {
        const fallbackNodes: WorkflowNode[] = phases.map((phase, index) => ({
          id: `${phase.id}-0`,
          name: phase.name,
          status: phase.status,
          executionIndex: 0,
          phase: phase,
          x: index * 220 + 120,
          y: 100,
        }));

        const fallbackEdges: WorkflowEdge[] = phases.slice(1).map((phase, index) => ({
          from: `${phases[index].id}-0`,
          to: `${phase.id}-0`,
          type: "pending" as const,
        }));

        return { nodes: fallbackNodes, edges: fallbackEdges };
      }

      return { nodes: [], edges: [] };
    }

    const transitions = new Map<string, { success?: string; failure?: string; depends_on?: string[] }>();
    const stepOrder: string[] = [];

    const steps: WorkflowStep[] = workflowDefinition.steps;

    steps.forEach((step, index) => {
      const stepId = step.id;
      stepOrder.push(stepId);
      const defaultNext = steps[index + 1]?.id;

      transitions.set(stepId, {
        success: step.on_success || defaultNext,
        failure: step.on_failure,
        depends_on: step.depends_on || [],
      });
    });

    // Create phase map - if no phases exist yet, create placeholder phases from workflow definition
    const phaseMap = new Map(phases.map((p) => [p.id, p]));

    // If we have no phases but have workflow steps, create placeholder phases
    if (phaseMap.size === 0 && workflowDefinition.steps) {
      steps.forEach((step) => {
        phaseMap.set(step.id, {
          id: step.id,
          name: step.name || step.id,
          status: "pending" as PhaseStatus,
        });
      });
    }

    const executionNodes: WorkflowNode[] = [];
    const executionEdges: WorkflowEdge[] = [];
    const executionCount = new Map<string, number>();
    const phasePositions = new Map<string, { col: number; rows: number[] }>();

    // Process visited phases
    visitedPhases.forEach((phaseId, index) => {
      const count = executionCount.get(phaseId) || 0;
      executionCount.set(phaseId, count + 1);

      const phase = phaseMap.get(phaseId);
      if (!phase) return;

      const nodeId = `${phaseId}-${count}`;
      const col = stepOrder.indexOf(phaseId);
      let row = 0;

      if (count > 0) {
        const positions = phasePositions.get(phaseId);
        if (positions) {
          row = Math.max(...positions.rows) + 1;
        }
      }

      if (!phasePositions.has(phaseId)) {
        phasePositions.set(phaseId, { col, rows: [] });
      }
      phasePositions.get(phaseId)!.rows.push(row);

      executionNodes.push({
        id: nodeId,
        name: phase.name,
        status: index < visitedPhases.length - 1 ? "completed" : phase.status,
        executionIndex: count,
        phase: phase,
        x: col * 220 + 120,
        y: row * 180 + 100,
      });

      if (index > 0) {
        const prevPhaseId = visitedPhases[index - 1];
        const prevCount = (executionCount.get(prevPhaseId) || 1) - 1;
        const prevNodeId = `${prevPhaseId}-${prevCount}`;
        const transition = transitions.get(prevPhaseId);
        const isFailure = transition?.failure === phaseId;

        executionEdges.push({
          from: prevNodeId,
          to: nodeId,
          type: isFailure ? "failure" : "success",
        });
      }
    });

    // Add all remaining phases from workflow definition as pending
    if (visitedPhases.length === 0) {
      // No execution yet - show all phases from workflow definition
      stepOrder.forEach((stepId, index) => {
        const phase = phaseMap.get(stepId);
        if (!phase) return;

        const nodeId = `${stepId}-pending`;
        executionNodes.push({
          id: nodeId,
          name: phase.name,
          status: "pending",
          executionIndex: 0,
          phase: phase,
          x: index * 220 + 120,
          y: 100,
        });

        // Add edge from previous step
        if (index > 0) {
          const prevStepId = stepOrder[index - 1];
          const prevNodeId = `${prevStepId}-pending`;
          executionEdges.push({
            from: prevNodeId,
            to: nodeId,
            type: "pending",
          });
        }
      });
    } else {
      // Execution in progress - show future phases
      const lastVisitedPhase = visitedPhases[visitedPhases.length - 1];
      const transition = transitions.get(lastVisitedPhase);
      const lastCount = (executionCount.get(lastVisitedPhase) || 1) - 1;
      const lastNodeId = `${lastVisitedPhase}-${lastCount}`;

      if (transition?.success && !visitedPhases.includes(transition.success)) {
        const nextPhase = phaseMap.get(transition.success);
        if (nextPhase) {
          const col = stepOrder.indexOf(transition.success);
          const nodeId = `${transition.success}-pending`;

          executionNodes.push({
            id: nodeId,
            name: nextPhase.name,
            status: "pending",
            executionIndex: 0,
            phase: nextPhase,
            x: col * 220 + 120,
            y: 100,
          });

          executionEdges.push({
            from: lastNodeId,
            to: nodeId,
            type: "pending",
          });
        }
      }

      if (
        transition?.failure &&
        transition.failure !== transition.success &&
        !visitedPhases.includes(transition.failure)
      ) {
        const failPhase = phaseMap.get(transition.failure);
        if (failPhase) {
          const col = stepOrder.indexOf(transition.failure);
          const nodeId = `${transition.failure}-pending-fail`;

          executionNodes.push({
            id: nodeId,
            name: failPhase.name,
            status: "pending",
            executionIndex: 0,
            phase: failPhase,
            x: col * 220 + 120,
            y: 280,
          });

          executionEdges.push({
            from: lastNodeId,
            to: nodeId,
            type: "pending",
          });
        }
      }
    }

    return { nodes: executionNodes, edges: executionEdges };
  }, [phases, visitedPhases, workflowDefinition]);

  const selectedNode = nodes.find((n) => n.id === selectedNodeId);
  const viewBoxWidth = Math.max(1400, nodes.length * 220 + 200);
  const viewBoxHeight = Math.max(600, (Math.max(...nodes.map((n) => n.y)) || 400) + 100);

  const handleNodeClick = (node: WorkflowNode) => {
    setSelectedNodeId(node.id);
    onPhaseClick?.(node.phase);
  };

  return (
    <div className="workflow-graph relative w-full h-full flex flex-col">
      {/* Empty state */}
      {nodes.length === 0 ? (
        <div className="flex-1 flex items-center justify-center bg-black/20 rounded-lg border border-white/10">
          <div className="text-center p-8">
            <AlertCircle className="h-12 w-12 text-muted-foreground mx-auto mb-4" />
            <h3 className="text-lg font-semibold text-white mb-2">No workflow data</h3>
            <p className="text-sm text-muted-foreground">
              Workflow definition or phases not yet loaded
            </p>
          </div>
        </div>
      ) : (
        <>
          {/* Graph SVG */}
          <div className="flex-1 bg-black/20 rounded-lg border border-white/10 overflow-auto">
            <svg
              className="w-full h-full min-h-[400px]"
              viewBox={`0 0 ${viewBoxWidth} ${viewBoxHeight}`}
              preserveAspectRatio="xMidYMid meet"
            >
          <defs>
            <marker
              id="arrow-success"
              markerWidth="10"
              markerHeight="10"
              refX="9"
              refY="3"
              orient="auto"
              markerUnits="strokeWidth"
            >
              <path d="M0,0 L0,6 L9,3 z" fill="#22c55e" />
            </marker>
            <marker
              id="arrow-failure"
              markerWidth="10"
              markerHeight="10"
              refX="9"
              refY="3"
              orient="auto"
              markerUnits="strokeWidth"
            >
              <path d="M0,0 L0,6 L9,3 z" fill="#ef4444" />
            </marker>
            <marker
              id="arrow-pending"
              markerWidth="10"
              markerHeight="10"
              refX="9"
              refY="3"
              orient="auto"
              markerUnits="strokeWidth"
            >
              <path d="M0,0 L0,6 L9,3 z" fill="#6b7280" />
            </marker>
          </defs>

          {/* Edges */}
          <g className="edges">
            {edges.map((edge, i) => {
              const fromNode = nodes.find((n) => n.id === edge.from);
              const toNode = nodes.find((n) => n.id === edge.to);
              if (!fromNode || !toNode) return null;

              const color =
                edge.type === "success"
                  ? "#22c55e"
                  : edge.type === "failure"
                  ? "#ef4444"
                  : "#6b7280";

              const isLoop = toNode.x <= fromNode.x;
              const marker = `url(#arrow-${edge.type})`;

              if (isLoop) {
                const offset = 60;
                return (
                  <path
                    key={`edge-${i}`}
                    d={`M ${fromNode.x + 80} ${fromNode.y}
                        C ${fromNode.x + 80 + offset} ${fromNode.y},
                          ${toNode.x - 80 - offset} ${toNode.y},
                          ${toNode.x - 80} ${toNode.y}`}
                    fill="none"
                    stroke={color}
                    strokeWidth="2"
                    strokeDasharray={edge.type === "pending" ? "5,5" : "none"}
                    markerEnd={marker}
                    opacity={edge.type === "pending" ? 0.5 : 1}
                  />
                );
              }

              return (
                <line
                  key={`edge-${i}`}
                  x1={fromNode.x + 80}
                  y1={fromNode.y}
                  x2={toNode.x - 80}
                  y2={toNode.y}
                  stroke={color}
                  strokeWidth="2"
                  strokeDasharray={edge.type === "pending" ? "5,5" : "none"}
                  markerEnd={marker}
                  opacity={edge.type === "pending" ? 0.5 : 1}
                />
              );
            })}
          </g>

          {/* Nodes */}
          <g className="nodes">
            {nodes.map((node) => {
              const colors = getNodeColors(node.status);
              const isCurrent = currentPhase === node.id.split("-")[0];
              const isSelected = selectedNodeId === node.id;
              const isHovered = hoveredNodeId === node.id;

              return (
                <g
                  key={node.id}
                  transform={`translate(${node.x}, ${node.y})`}
                  className="cursor-pointer"
                  onClick={() => handleNodeClick(node)}
                  onMouseEnter={() => setHoveredNodeId(node.id)}
                  onMouseLeave={() => setHoveredNodeId(null)}
                >
                  {/* Node background */}
                  <rect
                    x="-80"
                    y="-35"
                    width="160"
                    height="70"
                    rx="10"
                    fill={colors.bg}
                    stroke={isSelected ? "#ffffff" : isCurrent ? colors.borderActive : colors.border}
                    strokeWidth={isSelected ? "3" : isCurrent ? "3" : "2"}
                    className={cn(
                      "transition-all",
                      isCurrent && "animate-pulse",
                      isHovered && "brightness-125"
                    )}
                  />

                  {/* Status indicator */}
                  <circle cx="-60" cy="-15" r="7" fill={colors.statusDot} />

                  {/* Node label */}
                  <text
                    x="0"
                    y="-8"
                    textAnchor="middle"
                    fontSize="15"
                    fontWeight="600"
                    fill="white"
                    className="pointer-events-none"
                  >
                    {node.name}
                  </text>

                  {/* Execution count badge */}
                  {node.executionIndex > 0 && (
                    <>
                      <circle cx="60" cy="-15" r="12" fill="#ef4444" />
                      <text
                        x="60"
                        y="-10"
                        textAnchor="middle"
                        fontSize="11"
                        fontWeight="bold"
                        fill="white"
                        className="pointer-events-none"
                      >
                        {node.executionIndex + 1}
                      </text>
                    </>
                  )}

                  {/* Status text */}
                  <text
                    x="0"
                    y="18"
                    textAnchor="middle"
                    fontSize="12"
                    fill="#9ca3af"
                    className="pointer-events-none"
                  >
                    {node.status.replace("_", " ")}
                  </text>
                </g>
              );
            })}
          </g>
        </svg>
      </div>

      {/* Selected Phase Details */}
      {selectedNode && (
        <div className="mt-3 p-4 rounded-lg bg-black/40 border border-white/10 space-y-3">
          <div className="flex items-start justify-between">
            <div>
              <h3 className="text-base font-semibold text-white">{selectedNode.phase.name}</h3>
              {selectedNode.phase.description && (
                <p className="text-sm text-muted-foreground mt-1">{selectedNode.phase.description}</p>
              )}
            </div>
            <button
              onClick={() => setSelectedNodeId(null)}
              className="text-muted-foreground hover:text-white transition-colors"
            >
              <XCircle className="h-5 w-5" />
            </button>
          </div>

          {/* Metrics */}
          <div className="flex items-center gap-4 text-sm">
            {selectedNode.phase.started_at && selectedNode.phase.completed_at && (
              <span className="flex items-center gap-1.5 text-muted-foreground">
                <Clock className="h-3.5 w-3.5" />
                {formatDuration(
                  Math.floor(
                    (new Date(selectedNode.phase.completed_at).getTime() -
                      new Date(selectedNode.phase.started_at).getTime()) /
                      1000
                  )
                )}
              </span>
            )}

            {selectedNode.phase.metrics?.ai_cost_usd && selectedNode.phase.metrics.ai_cost_usd > 0 && (
              <span className="flex items-center gap-1.5 text-muted-foreground">
                <DollarSign className="h-3.5 w-3.5" />
                ${selectedNode.phase.metrics.ai_cost_usd.toFixed(3)}
              </span>
            )}

            {selectedNode.phase.artifacts && selectedNode.phase.artifacts.length > 0 && (
              <span className="flex items-center gap-1.5 text-muted-foreground">
                <FileText className="h-3.5 w-3.5" />
                {selectedNode.phase.artifacts.length} artifacts
              </span>
            )}

            {selectedNode.phase.requires_approval && (
              <span className="flex items-center gap-1.5 text-yellow-500">
                <AlertCircle className="h-3.5 w-3.5" />
                Requires Approval
              </span>
            )}
          </div>

          {/* Error Message */}
          {selectedNode.phase.error && (
            <div className="rounded-md bg-red-500/10 border border-red-500/30 px-3 py-2">
              <p className="text-sm text-red-400">{selectedNode.phase.error}</p>
            </div>
          )}
        </div>
      )}

      {/* Legend */}
      {nodes.length > 0 && (
        <div className="absolute bottom-4 right-4 bg-black/90 rounded-lg p-4 border border-white/10 shadow-lg">
          <div className="text-sm text-white font-semibold mb-3">Legend</div>
          <div className="space-y-2 text-xs">
            <div className="flex items-center gap-2">
              <div className="w-6 h-0.5 bg-green-500"></div>
              <span className="text-gray-300">Success path</span>
            </div>
            <div className="flex items-center gap-2">
              <div className="w-6 h-0.5 bg-red-500"></div>
              <span className="text-gray-300">Retry/failure path</span>
            </div>
            <div className="flex items-center gap-2">
              <svg width="24" height="2" className="opacity-50">
                <line x1="0" y1="1" x2="24" y2="1" stroke="#6b7280" strokeWidth="2" strokeDasharray="4,4" />
              </svg>
              <span className="text-gray-300">Pending path</span>
            </div>
            <div className="flex items-center gap-2">
              <div className="w-6 h-6 bg-red-500 rounded-full flex items-center justify-center text-white text-[11px] font-bold">
                2
              </div>
              <span className="text-gray-300">Retry count</span>
            </div>
          </div>
        </div>
      )}
        </>
      )}
    </div>
  );
}

function getNodeColors(status: PhaseStatus) {
  switch (status) {
    case "completed":
      return {
        bg: "#15803d",
        border: "#22c55e",
        borderActive: "#4ade80",
        statusDot: "#22c55e",
      };
    case "running":
      return {
        bg: "#1e40af",
        border: "#3b82f6",
        borderActive: "#60a5fa",
        statusDot: "#3b82f6",
      };
    case "failed":
      return {
        bg: "#991b1b",
        border: "#ef4444",
        borderActive: "#f87171",
        statusDot: "#ef4444",
      };
    case "awaiting_approval":
      return {
        bg: "#854d0e",
        border: "#eab308",
        borderActive: "#facc15",
        statusDot: "#eab308",
      };
    case "skipped":
      return {
        bg: "#374151",
        border: "#6b7280",
        borderActive: "#9ca3af",
        statusDot: "#6b7280",
      };
    case "pending":
    default:
      return {
        bg: "#1f2937",
        border: "#4b5563",
        borderActive: "#6b7280",
        statusDot: "#4b5563",
      };
  }
}
