/**
 * React Flow-based Workflow Graph
 *
 * Visual representation of pipeline workflow with custom nodes and edges.
 */

import { useMemo } from "react";
import {
  ReactFlow,
  Node,
  Edge,
  Background,
  Controls,
  NodeTypes,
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

    // Calculate positions using a vertical layer-based layout
    const layerWidth = 300;
    const layerHeight = 150;
    const layers = new Map<string, number>();
    const assignedLayers = new Set<number>();

    // Assign layers (vertical position) based on dependencies
    steps.forEach((step, index) => {
      let layer = 0;

      if (step.depends_on && step.depends_on.length > 0) {
        // Place after dependencies
        const depLayers = step.depends_on
          .map((dep) => layers.get(dep))
          .filter((lyr): lyr is number => lyr !== undefined);

        if (depLayers.length > 0) {
          layer = Math.max(...depLayers) + 1;
        }
      } else if (index > 0) {
        // No explicit dependencies - check if previous step leads here
        const prevStep = steps[index - 1];
        const prevLayer = layers.get(prevStep.id);
        if (prevLayer !== undefined) {
          layer = prevLayer + 1;
        }
      }

      // Ensure unique layer
      while (assignedLayers.has(layer)) {
        layer++;
      }

      layers.set(step.id, layer);
      assignedLayers.add(layer);
    });

    // Create nodes with vertical positioning
    steps.forEach((step) => {
      const phase = phaseMap.get(step.id);
      if (!phase) return;

      const layer = layers.get(step.id) || 0;
      const executionCount = executionCounts.get(step.id) || 0;
      const isCurrent = currentPhase === step.id;

      flowNodes.push({
        id: step.id,
        type: "phaseNode",
        position: { x: layerWidth / 2, y: layer * layerHeight },
        sourcePosition: Position.Bottom,
        targetPosition: Position.Top,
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

      // Success edge (straight down)
      const successTarget = step.on_success || defaultNext;
      if (successTarget) {
        flowEdges.push({
          id: `${step.id}-success-${successTarget}`,
          source: step.id,
          target: successTarget,
          type: "straight",
          animated: currentPhase === step.id,
          style: { stroke: "#22c55e", strokeWidth: 2 },
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: "#22c55e",
          },
        });
      }

      // Failure edge (curved on the side if it's a retry/loop back)
      if (step.on_failure && step.on_failure !== successTarget) {
        const sourceLayer = layers.get(step.id) || 0;
        const targetLayer = layers.get(step.on_failure) || 0;
        const isLoopBack = targetLayer <= sourceLayer;

        flowEdges.push({
          id: `${step.id}-failure-${step.on_failure}`,
          source: step.id,
          target: step.on_failure,
          sourceHandle: isLoopBack ? "source-right" : undefined,
          targetHandle: isLoopBack ? "target-left" : undefined,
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
      </ReactFlow>
    </div>
  );
}
