/**
 * React Flow-based Workflow Graph
 *
 * Visual representation of pipeline workflow with custom nodes and edges.
 */

import { useCallback, useMemo } from "react";
import {
  ReactFlow,
  Node,
  Edge,
  Background,
  Controls,
  MiniMap,
  NodeTypes,
  EdgeTypes,
  MarkerType,
  Position,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import "./workflow-graph-flow.css";
import { Phase, PhaseStatus } from "../types";
import { PhaseNode } from "./phase-node";

interface WorkflowGraphFlowProps {
  phases: Phase[];
  visitedPhases: string[];
  currentPhase: string | null;
  workflowDefinition: any;
  onPhaseClick?: (phase: Phase) => void;
}

interface WorkflowStep {
  id: string;
  name: string;
  depends_on?: string[];
  on_success?: string;
  on_failure?: string;
}

export function WorkflowGraphFlow({
  phases,
  visitedPhases,
  currentPhase,
  workflowDefinition,
  onPhaseClick,
}: WorkflowGraphFlowProps) {
  // Create phase lookup map
  const phaseMap = useMemo(() => {
    const map = new Map(phases.map((p) => [p.id, p]));

    // If we have no phases but have workflow steps, create placeholder phases
    if (map.size === 0 && workflowDefinition?.steps) {
      workflowDefinition.steps.forEach((step: WorkflowStep) => {
        map.set(step.id, {
          id: step.id,
          name: step.name || step.id,
          status: "pending" as PhaseStatus,
        });
      });
    }

    return map;
  }, [phases, workflowDefinition]);

  // Track execution counts for retry visualization
  const executionCounts = useMemo(() => {
    const counts = new Map<string, number>();
    visitedPhases.forEach((phaseId) => {
      counts.set(phaseId, (counts.get(phaseId) || 0) + 1);
    });
    return counts;
  }, [visitedPhases]);

  // Convert workflow definition to React Flow nodes and edges
  const { nodes, edges } = useMemo(() => {
    if (!workflowDefinition?.steps) {
      return { nodes: [], edges: [] };
    }

    const steps: WorkflowStep[] = workflowDefinition.steps;
    const flowNodes: Node[] = [];
    const flowEdges: Edge[] = [];

    // Calculate positions using a simple column-based layout
    const columnWidth = 280;
    const rowHeight = 120;
    const columns = new Map<string, number>();
    const assignedColumns = new Set<number>();

    // Assign columns based on dependencies
    steps.forEach((step, index) => {
      let column = 0;

      if (step.depends_on && step.depends_on.length > 0) {
        // Place after dependencies
        const depColumns = step.depends_on
          .map((dep) => columns.get(dep))
          .filter((col): col is number => col !== undefined);

        if (depColumns.length > 0) {
          column = Math.max(...depColumns) + 1;
        }
      } else if (index > 0) {
        // No explicit dependencies - check if previous step leads here
        const prevStep = steps[index - 1];
        const prevColumn = columns.get(prevStep.id);
        if (prevColumn !== undefined) {
          column = prevColumn + 1;
        }
      }

      // Ensure unique column
      while (assignedColumns.has(column)) {
        column++;
      }

      columns.set(step.id, column);
      assignedColumns.add(column);
    });

    // Create nodes
    steps.forEach((step) => {
      const phase = phaseMap.get(step.id);
      if (!phase) return;

      const column = columns.get(step.id) || 0;
      const executionCount = executionCounts.get(step.id) || 0;
      const isCurrent = currentPhase === step.id;

      flowNodes.push({
        id: step.id,
        type: "phaseNode",
        position: { x: column * columnWidth, y: 50 },
        data: {
          phase,
          executionCount,
          isCurrent,
          onPhaseClick,
        },
      });
    });

    // Create edges from workflow definition
    steps.forEach((step, index) => {
      const defaultNext = steps[index + 1]?.id;

      // Success edge
      const successTarget = step.on_success || defaultNext;
      if (successTarget) {
        flowEdges.push({
          id: `${step.id}-success-${successTarget}`,
          source: step.id,
          target: successTarget,
          type: "smoothstep",
          animated: currentPhase === step.id,
          style: { stroke: "#22c55e", strokeWidth: 2 },
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: "#22c55e",
          },
        });
      }

      // Failure edge (if different from success)
      if (step.on_failure && step.on_failure !== successTarget) {
        flowEdges.push({
          id: `${step.id}-failure-${step.on_failure}`,
          source: step.id,
          target: step.on_failure,
          type: "smoothstep",
          animated: false,
          style: { stroke: "#ef4444", strokeWidth: 2, strokeDasharray: "5 5" },
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: "#ef4444",
          },
          label: "retry",
          labelStyle: { fill: "#ef4444", fontSize: 10 },
          labelBgStyle: { fill: "#1f2937" },
        });
      }
    });

    return { nodes: flowNodes, edges: flowEdges };
  }, [workflowDefinition, phaseMap, executionCounts, currentPhase, onPhaseClick]);

  const nodeTypes: NodeTypes = useMemo(
    () => ({
      phaseNode: PhaseNode,
    }),
    []
  );

  if (nodes.length === 0) {
    return (
      <div className="flex-1 flex items-center justify-center bg-black/20 rounded-lg border border-white/10">
        <div className="text-center p-8">
          <h3 className="text-lg font-semibold text-white mb-2">No workflow data</h3>
          <p className="text-sm text-muted-foreground">
            Workflow definition or phases not yet loaded
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="w-full h-full">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        attributionPosition="bottom-left"
        className="bg-black/20 rounded-lg border border-white/10"
        minZoom={0.5}
        maxZoom={1.5}
        defaultViewport={{ x: 0, y: 0, zoom: 0.9 }}
      >
        <Background color="#374151" gap={16} size={1} />
        <Controls className="bg-black/80 border border-white/10 rounded-lg" />
        <MiniMap
          className="bg-black/80 border border-white/10 rounded-lg"
          nodeColor={(node) => {
            const status = node.data?.phase?.status;
            switch (status) {
              case "completed":
                return "#22c55e";
              case "running":
                return "#3b82f6";
              case "failed":
                return "#ef4444";
              case "awaiting_approval":
                return "#eab308";
              default:
                return "#6b7280";
            }
          }}
        />
      </ReactFlow>
    </div>
  );
}
