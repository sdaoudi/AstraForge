# Workflow Graph Components

React Flow-based visualization for DevFactory pipeline workflows.

## Components

### `WorkflowGraphFlow`
Main component that orchestrates the workflow visualization using React Flow.

**Features:**
- Automatic layout based on workflow dependencies
- Interactive zoom/pan controls
- Minimap for navigation
- Support for retry loops and failure paths
- Real-time status updates
- Handles empty states (no phases yet)

**Props:**
- `phases`: Array of executed Phase objects
- `visitedPhases`: Array of phase IDs in execution order
- `currentPhase`: ID of currently executing phase
- `workflowDefinition`: Parsed workflow YAML with steps
- `onPhaseClick`: Callback when a phase node is clicked

### `PhaseNode`
Custom React Flow node component for individual workflow phases.

**Features:**
- Status-based styling (pending, running, completed, failed, etc.)
- Execution count badges for retries
- Inline metrics (duration, cost, artifacts)
- Error display
- Responsive hover and selection states

## Workflow Definition Structure

The component expects a workflow definition with this structure:

```typescript
{
  name: string;
  version: string;
  steps: Array<{
    id: string;
    name: string;
    depends_on?: string[];
    on_success?: string;
    on_failure?: string;
  }>;
}
```

## Phase Object Structure

```typescript
{
  id: string;
  name: string;
  status: "pending" | "running" | "completed" | "failed" | "awaiting_approval" | "skipped";
  started_at?: string;
  completed_at?: string;
  error?: string;
  artifacts?: Array<{path: string, type: string}>;
  metrics?: {
    ai_cost_usd?: number;
    duration_seconds?: number;
  };
}
```

## Edge Types

- **Success edges** (green solid): Normal flow from one phase to the next
- **Failure/retry edges** (red dashed): Loops back when a phase fails
- **Pending edges** (gray dashed): Future paths not yet executed

## Styling

Custom dark theme styling is applied via `workflow-graph-flow.css` to match the AstraForge UI:
- Dark backgrounds with transparency
- White/colored borders
- Themed controls and minimap
- Status-based node colors

## Usage Example

```tsx
import { WorkflowGraphFlow } from "./workflow-graph-flow";

function PipelineView({ pipelineData }) {
  return (
    <div className="h-[600px]">
      <WorkflowGraphFlow
        phases={pipelineData.pipeline.phases}
        visitedPhases={pipelineData.pipeline.visited_phases || []}
        currentPhase={pipelineData.pipeline.current_phase}
        workflowDefinition={pipelineData.pipeline.workflow_definition}
        onPhaseClick={(phase) => console.log("Clicked:", phase)}
      />
    </div>
  );
}
```

## Features

### Empty State Handling
When no phases exist yet (pipeline hasn't started), the component automatically creates placeholder phases from the workflow definition.

### Retry Visualization
When a phase is executed multiple times (retries), a red badge shows the execution count, and red dashed edges show the retry path.

### Current Phase Highlighting
The currently executing phase has a pulsing white ring to draw attention.

### Interactive Selection
Click any phase node to trigger the `onPhaseClick` callback and show details in the parent component.

### Responsive Layout
The graph automatically adjusts to fit the available space and allows zooming/panning for large workflows.
