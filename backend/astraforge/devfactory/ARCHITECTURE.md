# DevFactory Architecture

## Code Reuse Strategy

### Problem
DevFactory's CodexAgentWrapper was duplicating logic from CodexWorkspaceOperator, creating maintenance issues. When Codex CLI behavior changes or new features are added, updates would need to be made in multiple places.

### Solution: Delegation Pattern

**CodexAgentWrapper now delegates to CodexWorkspaceOperator** for all Codex-specific logic:

```
┌─────────────────────────────────────────┐
│   MultiAgentWorkspaceOperator           │
│   (Orchestrates pipeline phases)        │
└───────────┬─────────────────────────────┘
            │
            │ calls agent.run()
            ▼
┌─────────────────────────────────────────┐
│   CodexAgentWrapper                     │
│   - Creates mock Request from prompt    │
│   - Delegates to CodexWorkspaceOperator │
└───────────┬─────────────────────────────┘
            │
            │ delegates to
            ▼
┌─────────────────────────────────────────┐
│   CodexWorkspaceOperator                │
│   - _codex_command(): Build CLI command │
│   - _read_history_file(): Read history  │
│   - _read_final_message(): Read output  │
│   - _history_last_assistant(): Parse    │
└─────────────────────────────────────────┘
```

## Key Benefits

1. **Single Source of Truth**: All Codex CLI logic lives in `CodexWorkspaceOperator`
2. **Automatic Updates**: When Codex CLI changes, only update `CodexWorkspaceOperator`
3. **Feature Inheritance**: New Codex features (image support, reasoning modes, etc.) automatically work in DevFactory
4. **Zero Duplication**: No duplicated command building, history parsing, or message extraction

## Implementation Details

### CodexAgentWrapper Delegation

The wrapper creates a minimal `Request` object from the phase parameters:

```python
request = Request(
    id="devfactory-phase",
    tenant_id="",
    sender="",
    payload=RequestPayload(
        title=prompt,
        description=prompt,
    ),
    metadata={
        "llm": {
            "provider": provider,
            "model": model,
        }
    }
)
```

Then delegates to CodexWorkspaceOperator:

```python
# Build command (includes env vars, image handling, trust level, etc.)
command = self.codex_operator._codex_command(request, workspace)

# Execute
result = self.runner.run(command, stream=stream, allow_failure=True)

# Extract results using CodexWorkspaceOperator's parsing logic
history = self.codex_operator._read_history_file(workspace, stream)
final_message = self.codex_operator._read_final_message(workspace, stream)
if not final_message and history:
    final_message = self.codex_operator._history_last_assistant(history)
```

### Shared Workspace Utilities

All agents and the orchestrator share workspace command wrapping via `workspace_utils.py`:

```python
from ..workspace_utils import wrap_exec_command

# Used by BaseAgentWrapper, MultiAgentWorkspaceOperator
command = wrap_exec_command(identifier, mode, ["git", "diff"], cwd=path)
```

## File Structure

```
devfactory/
├── workspace_utils.py              # Shared command wrapping
├── agents/
│   ├── base.py                     # BaseAgentWrapper (uses workspace_utils)
│   ├── codex.py                    # CodexAgentWrapper (delegates to CodexWorkspaceOperator)
│   └── claude_code.py              # ClaudeCodeAgentWrapper
├── orchestrator.py                 # MultiAgentWorkspaceOperator (uses workspace_utils)
└── infrastructure/workspaces/
    └── codex.py                    # CodexWorkspaceOperator (single source of truth)
```

## Testing Strategy

When testing CodexAgentWrapper, mock `CodexWorkspaceOperator` methods to verify delegation:

```python
def test_codex_agent_delegates_to_operator(mocker):
    mock_codex_command = mocker.patch.object(
        CodexWorkspaceOperator,
        '_codex_command',
        return_value=['codex', '--model', 'gpt-4', 'test prompt']
    )

    wrapper = CodexAgentWrapper(runner, proxy_url)
    wrapper.run(workspace, prompt, artifacts, model='gpt-4', provider='openai', stream=stream)

    # Verify delegation occurred
    assert mock_codex_command.called
```

## Future Agents

New agents should follow the same pattern:

1. **If reusable logic exists**: Delegate to existing operator
2. **If new agent**: Inherit from `BaseAgentWrapper`, use `workspace_utils`
3. **Never duplicate**: Extract common logic to shared modules

### Placeholder Pattern

For agents not yet implemented, create a placeholder that:

```python
class GeminiAgentWrapper(BaseAgentWrapper):
    """
    Placeholder wrapper for Google Gemini API agent.

    TODO: Implement Gemini integration when ready.
    """

    def run(self, workspace, prompt, artifacts, *, model, provider, stream):
        stream({"event": "warning", "message": "Gemini not yet implemented"})

        return AgentOutcome(
            status="failed",
            exit_code=1,
            history="",
            final_message="Gemini agent not yet implemented. Use Codex or Claude Code.",
            failure_reason="Gemini agent not implemented",
            metrics={"implementation_status": "placeholder"},
        )
```

**Benefits of placeholders:**
- Maintains consistent interface (implements AgentWrapper protocol)
- Provides clear error message if accidentally used
- Documents future implementation requirements in docstring
- Easy to find with `grep "TODO: Implement"`

## Maintenance

When updating Codex CLI:

1. ✅ Update `CodexWorkspaceOperator._codex_command()`
2. ✅ DevFactory automatically uses new logic
3. ✅ Single SWE agent automatically uses new logic
4. ❌ No need to update `CodexAgentWrapper`
5. ❌ No duplicate code to maintain
