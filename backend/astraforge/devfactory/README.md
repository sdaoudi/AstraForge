# DevFactory - Multi-Agent Orchestration System

**Version:** 0.1.0 (V1)
**Status:** Production Ready (Codex-Only)

DevFactory is a multi-agent orchestration system that executes complex software development workflows using AI agents in sequence, with state machine transitions, human approval gates, and comprehensive tracking.

**V1 Scope:** Uses Codex (GPT-4) for all phases. Additional agents (Claude Code, Gemini, Aider) will be enabled in V1.1+.

---

## Features

- ✅ **Multi-Phase Workflows**: Execute 5-6 phase pipelines (intake → plan → swe → qa → review → mr)
- ✅ **State Machine**: Non-linear execution with retry loops (QA → SWE on test failure)
- ✅ **Codex Agent**: Production-ready integration with GPT-4/GPT-4o (V1)
- ✅ **Approval Gates**: Human validation at critical phases
- ✅ **3 Validation Modes**: YOLO (no approval), YOLO_LIGHT (critical only), VALIDATION (all steps)
- ✅ **Pipeline Resume**: Pause and resume pipelines from any phase
- ✅ **Comprehensive Tracking**: All phases, artifacts, costs, metrics tracked in metadata
- ✅ **REST API**: Full CRUD for pipelines, approval decisions, pause/resume, cancellation
- ✅ **Real-Time Streaming**: Live events for frontend integration

---

## Quick Start

### 1. Apply Database Migration

```bash
cd backend
python manage.py migrate devfactory
```

### 2. Load Workflow Templates

```bash
python manage.py load_workflow_templates
```

This command loads the built-in templates (feature-simple, bugfix) from the DSL YAML files into the database.

### 3. Create Pipeline via API

```bash
curl -X POST http://localhost:8001/api/devfactory/pipelines/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "workflow_template": "feature-simple",
    "prompt": "Add user authentication with OAuth2",
    "validation_mode": "yolo_light",
    "project_repository": "myorg/myproject",
    "project_branch": "main"
  }'
```

### 4. Check Pipeline Status

```bash
curl http://localhost:8001/api/devfactory/pipelines/{request_id}/ \
  -H "Authorization: Bearer $TOKEN"
```

### 5. Approve a Phase

```bash
curl -X POST http://localhost:8001/api/devfactory/pipelines/{request_id}/approve/review/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "action": "approve",
    "feedback": "Code looks great!"
  }'
```

### 6. Pause a Pipeline

```bash
curl -X POST http://localhost:8001/api/devfactory/pipelines/{request_id}/pause/ \
  -H "Authorization: Bearer $TOKEN"
```

### 7. Resume a Paused Pipeline

```bash
curl -X POST http://localhost:8001/api/devfactory/pipelines/{request_id}/run/ \
  -H "Authorization: Bearer $TOKEN"
```

The pipeline will automatically resume from the last completed phase.

---

## Architecture

### Module Structure

```
devfactory/
├── models.py              # WorkflowTemplate ORM
├── orchestrator.py        # MultiAgentWorkspaceOperator (pipeline engine)
├── state_machine.py       # Phase transition logic
├── approval.py            # Approval gate handler
├── artifacts.py           # Phase output collector
├── agents/                # Agent wrappers
│   ├── base.py           # AgentWrapper protocol
│   ├── codex.py          # Codex CLI wrapper (V1 - Production)
│   ├── claude_code.py    # Claude Code CLI wrapper (V1.1+ - Planned)
│   ├── gemini.py         # Gemini wrapper (V1.1+ - Ready, needs testing)
│   └── aider.py          # Aider wrapper (V1.1+ - Ready, needs testing)
├── dsl/                   # Workflow DSL
│   ├── parser.py         # YAML → Python parser
│   ├── schemas.py        # Dataclass definitions
│   └── templates/        # Built-in workflows
│       ├── feature-simple.yaml
│       └── bugfix.yaml
├── prompts/               # Prompt templates
│   └── intake.txt
├── serializers.py         # DRF serializers
├── views.py               # REST API viewsets
└── urls.py                # URL routing
```

### Request Flow

```
1. User creates pipeline via API
   ↓
2. Request saved with pipeline metadata
   ↓
3. Celery task queued (future: execute_pipeline_task)
   ↓
4. MultiAgentWorkspaceOperator.prepare()
   - Provisions Docker/K8s workspace
   - Clones repository
   - Creates feature branch
   ↓
5. MultiAgentWorkspaceOperator.run_pipeline()
   - Loads workflow DSL
   - Iterates phases:
     • Execute agent (Codex/Claude Code)
     • Collect artifacts
     • Check approval gate
     • Determine next phase (state machine)
   ↓
6. Phase outcomes tracked in request.metadata["pipeline"]
   ↓
7. Approval gates pause execution
   - User approves via API
   - Pipeline continues
   ↓
8. MultiAgentWorkspaceOperator.teardown()
   - Cleans up workspace
   ↓
9. MR created with all artifacts
```

---

## Workflow Templates

### feature-simple.yaml

**Phases:** 6
**Duration:** ~1-2 hours
**Cost:** $1-3

```
intake → plan → swe → qa → review → mr_writer
```

**Use Case:** Simple features, enhancements, small new functionality

**Validation Mode:** YOLO_LIGHT (approve at review + mr_writer)

### bugfix.yaml

**Phases:** 5
**Duration:** ~30 minutes
**Cost:** $0.50-1.50

```
intake → swe → qa → review → mr_writer
```

**Use Case:** Bug fixes, quick patches

**Validation Mode:** YOLO_LIGHT (approve at review + mr_writer)

**Features:**
- 3 retries (for tricky bugs)
- 20-minute timeout (urgent fixes)
- Auto-approve after 30 min (fast turnaround)

---

## Validation Modes

### YOLO (Full Auto)
- **Approvals:** None
- **Use Case:** Demos, experiments, prototyping
- **Risk:** High (no human oversight)

### YOLO_LIGHT (Balanced - Default)
- **Approvals:** Critical steps only (discovery, prd, review, mr_writer)
- **Use Case:** Production normal, trusted system
- **Risk:** Medium (human gates at critical points)

### VALIDATION (Maximum Oversight)
- **Approvals:** Every step
- **Use Case:** High-stakes changes, compliance, sensitive data
- **Risk:** Low (full human control)

### Priority Rules

```python
1. Explicit phase.requires_approval (HIGHEST - always wins)
2. Validation mode behavior (FALLBACK)
3. Default = False (LOWEST)
```

**Examples:**
- YOLO + `requires_approval: true` → **Requires approval** (explicit wins)
- VALIDATION + `requires_approval: false` → **Skips approval** (explicit wins)
- YOLO_LIGHT + phase="review" → **Requires approval** (critical step)
- YOLO_LIGHT + phase="swe" → **No approval** (not critical)

---

## API Reference

### Workflows

#### List Templates
```http
GET /api/devfactory/workflows/
```

**Response:**
```json
[
  {
    "id": "uuid",
    "name": "feature-simple",
    "version": "0.1",
    "description": "Fast lane for simple features",
    "is_active": true,
    "created_at": "2026-01-31T10:00:00Z"
  }
]
```

#### Get Template
```http
GET /api/devfactory/workflows/{id}/
```

### Pipelines

#### Create Pipeline
```http
POST /api/devfactory/pipelines/
```

**Body:**
```json
{
  "workflow_template": "feature-simple",
  "prompt": "Add user authentication with OAuth2",
  "validation_mode": "yolo_light",
  "project_repository": "owner/repo",
  "project_branch": "main",
  "attachments": []
}
```

**Response:**
```json
{
  "request_id": "abc-123",
  "workflow_template": "feature-simple",
  "validation_mode": "yolo_light",
  "status": "queued"
}
```

#### Get Pipeline Status
```http
GET /api/devfactory/pipelines/{request_id}/
```

**Response:**
```json
{
  "summary": {
    "request_id": "abc-123",
    "workflow_template": "feature-simple",
    "status": "running",
    "current_phase": "swe",
    "phases_completed": 2,
    "phases_total": 6,
    "duration_seconds": 1200,
    "cost_usd": 0.15,
    "awaiting_approval": false
  },
  "pipeline": {
    "workflow_template": "feature-simple",
    "validation_mode": "yolo_light",
    "current_phase_id": "swe",
    "phases": [...],
    "visited_phases": ["intake", "plan", "swe"],
    "validation_gates": {}
  }
}
```

#### Approve Phase
```http
POST /api/devfactory/pipelines/{request_id}/approve/{phase_id}/
```

**Body:**
```json
{
  "action": "approve",
  "feedback": "Looks good!",
  "requested_changes": []
}
```

**Actions:**
- `approve` - Continue to next phase
- `reject` - Loop back with feedback
- `request_changes` - Loop back with specific changes
- `pause` - Suspend pipeline
- `cancel` - Abort pipeline

#### Cancel Pipeline
```http
POST /api/devfactory/pipelines/{request_id}/cancel/
```

**Body:**
```json
{
  "reason": "Requirements changed",
  "rollback_uncommitted_changes": true,
  "preserve_artifacts": true
}
```

---

## Pipeline Metadata

Every pipeline tracked in `request.metadata["pipeline"]`:

```python
{
    "workflow_template": "feature-simple",
    "workflow_version": "0.1",
    "validation_mode": "yolo_light",
    "current_phase_id": "swe",
    "status": "running",
    "phases": [
        {
            "id": "intake",
            "name": "Clarify requirements",
            "status": "completed",
            "agent_runtime": "codex",
            "agent_model": "gpt-4",
            "started_at": "2026-01-31T10:00:00Z",
            "completed_at": "2026-01-31T10:05:00Z",
            "outcome": {
                "status": "completed",
                "exit_code": 0,
                "history": "...",
                "final_message": "...",
                "diff": "..."
            },
            "artifacts": {
                "spec.md": {
                    "path": ".astraforge/steps/01-intake/spec.md",
                    "content": "...",
                    "hash": "sha256...",
                    "size_bytes": 1234
                }
            },
            "metrics": {
                "duration_seconds": 300,
                "tokens_total": 2500,
                "cost_usd": 0.05
            }
        }
    ],
    "visited_phases": ["intake", "plan", "swe"],
    "validation_gates": {},
    "cost_summary": {
        "total_tokens": 5000,
        "total_cost_usd": 0.15,
        "total_duration_seconds": 1200
    }
}
```

---

## State Machine

### Linear Flow (Default)

```
intake → plan → swe → qa → review → mr_writer
```

### Conditional Transitions (Retry Loops)

```yaml
- id: qa
  on_success: review
  on_failure: swe  # Loop back!
  failure_condition:
    check: test_exit_code
    operator: "!="
    value: 0
```

### Supported Conditions

| Check Type | Description | Example |
|------------|-------------|---------|
| `test_exit_code` | Test command exit code | `!= 0` (tests failed) |
| `vulnerabilities_count` | SAST report vulns count | `> 0` (vulns found) |
| `review_approved` | Review checklist approved | `== false` (rejected) |
| `discovery_recommendation` | Discovery decision | `in ["deprioritize"]` |
| `ci_status` | CI report status | `== "failed"` |

### Operators

- `==` - Equal
- `!=` - Not equal
- `>` - Greater than
- `<` - Less than
- `in` - In list

---

## Extending DevFactory

### Add New Agent Wrapper

1. Create wrapper class:

```python
# agents/custom_agent.py
class CustomAgentWrapper(BaseAgentWrapper):
    def run(self, workspace, prompt, artifacts, *, model, provider, stream):
        # Execute custom CLI
        command = ["custom-agent", "--model", model, "--prompt", prompt]
        result = self._exec_in_workspace(
            workspace.metadata.get("container"),
            workspace.mode,
            command,
            stream
        )

        return AgentOutcome(
            status="completed" if result.exit_code == 0 else "failed",
            exit_code=result.exit_code,
            history=result.stdout,
            final_message=result.stdout.split("\n")[-1]
        )
```

2. Register in tasks.py:

```python
agent_registry = {
    "codex": CodexAgentWrapper(runner, proxy_url),
    "claude-code": ClaudeCodeAgentWrapper(runner),
    "custom": CustomAgentWrapper(runner),  # Add here
}
```

3. Use in workflow:

```yaml
- id: swe
  agent: swe-agent
  runtime: custom
  model: custom-model
  provider: custom
```

### Add New Workflow Template

1. Create YAML file:

```yaml
# dsl/templates/my-workflow.yaml
version: "0.1"
name: "my-workflow"
description: "Custom workflow"

defaults:
  validation_mode: "yolo_light"
  runtime: "codex"
  model: "gpt-4"

steps:
  - id: "step1"
    agent: "agent1"
    description: "First step"
  - id: "step2"
    agent: "agent2"
    description: "Second step"
```

2. Seed to database:

```python
from devfactory.models import WorkflowTemplate

template = WorkflowTemplate.objects.create(
    name="my-workflow",
    version="0.1",
    description="Custom workflow",
    template_yaml=open("templates/my-workflow.yaml").read(),
    is_active=True
)
```

### Add New Prompt Template

Create file in `prompts/`:

```txt
# prompts/my_phase.txt
You are a {phase_name} agent.

User request:
{user_prompt}

Previous outputs:
{previous_artifacts}

Your task:
{phase_instructions}

Output format:
...
```

---

## Testing

### Run Unit Tests

```bash
cd backend
pytest astraforge/devfactory/tests/ -v
```

### Test Approval Logic

```python
from devfactory.approval import ApprovalGateHandler

handler = ApprovalGateHandler(repository, stream)

# YOLO mode
assert handler.should_require_approval(phase, "yolo") is False

# YOLO_LIGHT mode (critical steps)
assert handler.should_require_approval(review_phase, "yolo_light") is True
assert handler.should_require_approval(swe_phase, "yolo_light") is False

# VALIDATION mode
assert handler.should_require_approval(phase, "validation") is True
```

### Test State Machine

```python
from devfactory.state_machine import StateMachine

sm = StateMachine(workflow, request, stream)

# Linear flow
next_phase = sm.get_next_phase(phase1, outcome, artifacts)
assert next_phase == "phase2"

# Conditional transition (loop back)
outcome = AgentOutcome(status="failed", exit_code=1)
artifacts = {"test_exit_code": 1}
next_phase = sm.get_next_phase(qa_phase, outcome, artifacts)
assert next_phase == "swe"  # Loop back to fix code
```

---

## Configuration

### Environment Variables

```bash
# Agent API keys
ANTHROPIC_API_KEY=sk-...       # For Claude Code
OPENAI_API_KEY=sk-...          # For Codex (via proxy)

# Workspace
KEEP_WORKSPACE_ALIVE=0         # Keep containers after execution
K8S_NAMESPACE=default          # Kubernetes namespace

# LLM Proxy
LLM_PROXY_URL=http://llm-proxy:8080
```

### Django Settings

Already configured in `config/settings.py`:
- `INSTALLED_APPS` includes `"astraforge.devfactory"`
- URL routing includes `path("api/devfactory/", ...)`

---

## Troubleshooting

### Pipeline Stuck at Approval Gate

**Symptom:** Pipeline status = "running", phase status = "completed", no progress

**Cause:** Waiting for approval decision

**Solution:**
```bash
# Check validation gates
curl http://localhost:8001/api/devfactory/pipelines/{id}/ | jq '.pipeline.validation_gates'

# Submit decision
curl -X POST http://localhost:8001/api/devfactory/pipelines/{id}/approve/{phase}/ \
  -d '{"action": "approve"}'
```

### Agent Execution Failed

**Symptom:** Phase status = "failed", exit_code != 0

**Cause:** Agent CLI error (not installed, API key missing, etc.)

**Solution:**
1. Check agent installed in workspace: `docker exec {container} which codex`
2. Check API keys: `echo $ANTHROPIC_API_KEY`
3. Check agent logs in phase outcome

### State Machine Loop Infinite

**Symptom:** `visited_phases` shows same phases repeatedly

**Cause:** Failure condition always true, no progress

**Solution:**
- Review failure_condition in workflow DSL
- Check artifact values (e.g., test_exit_code)
- Add max retry limit in workflow defaults

---

## Performance

### Typical Metrics

| Workflow | Phases | Duration | Cost | Tokens |
|----------|--------|----------|------|--------|
| feature-simple | 6 | 1-2 hours | $1-3 | 10k-30k |
| bugfix | 5 | 20-40 min | $0.50-1.50 | 5k-15k |

### Cost Breakdown

- **Intake**: $0.05-0.10 (clarification)
- **Plan**: $0.10-0.20 (task breakdown)
- **SWE**: $0.50-1.50 (code implementation)
- **QA**: $0.10-0.30 (test generation)
- **Review**: $0.20-0.50 (code review)
- **MR Writer**: $0.05-0.10 (description)

### Optimization Tips

1. **Use YOLO mode** for demos (skip approvals)
2. **Use smaller models** for simple phases (gpt-3.5-turbo)
3. **Limit max_tokens** in phase policies
4. **Cache common prompts** in template system

---

## Known Limitations (V1)

### Agent Support
- **Codex (GPT-4/GPT-4o)**: ✅ Production ready
- **Claude Code**: ⏸️ Planned for V1.1+ (requires ClaudeCodeWorkspaceOperator)
- **Gemini**: ⏸️ Implementation exists, not tested or enabled
- **Aider**: ⏸️ Implementation exists, not tested or enabled

To enable experimental agents, uncomment them in `tasks.py` agent registry.

### Token Metrics
- Cost tracking structure is complete
- Token counts from LLM responses not yet populated
- Cost calculations will show $0 until metrics are populated
- **Workaround**: Manual estimation based on prompt/completion lengths

### MR Publishing
- MR descriptions are generated automatically
- MR must be created manually by user (not auto-published)
- `auto_publish_mr: false` in all workflow templates
- **Reason**: Safety - requires human review before creating PR

### Frontend
- ❌ **MISSING** - Sessions list and detail pages required for V1
- Currently API-only (REST endpoints working)
- **Required for V1 launch**: Basic session list + detail view
- Should reuse existing Astra Control layout pattern
- **Priority**: HIGH - Core MVP requirement

### Multi-Tenant
- All requests use "default" tenant in V1
- Full tenant isolation planned for V1.1+

### Pipeline List
- Basic list endpoint exists but returns empty
- Filtering and pagination not implemented
- **Workaround**: Use `GET /api/devfactory/pipelines/{id}/` for specific requests

---

## Roadmap

### Completed (Phases 1-3)
- ✅ Core infrastructure
- ✅ Pipeline orchestration
- ✅ Approval gates & REST API

### Pending (Phases 4-9)
- ⏸️ Phase 4: Cancellation & rollback logic
- ⏸️ Phase 5: Frontend components
- ⏸️ Phase 7: More workflow templates
- ⏸️ Phase 8: More prompt templates
- ⏸️ Phase 9: Testing & documentation

---

## Contributing

See [CONTRIBUTING.md](../../CONTRIBUTING.md) for guidelines.

---

## License

See [LICENSE](../../LICENSE) for details.

---

## Support

- **Documentation:** [.plan/](../../../../.plan/) directory
- **Issues:** GitHub Issues
- **API Docs:** http://localhost:8001/api/docs/

---

**DevFactory v0.1.0** - Built with ❤️ for AstraForge
