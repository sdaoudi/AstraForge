/**
 * Create Pipeline Dialog Component
 *
 * Modal form for creating a new DevFactory pipeline.
 */

import { useState, useMemo } from "react";
import { useForm, Controller } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";
import { toast } from "sonner";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Loader2, Upload, X, Search, ExternalLink } from "lucide-react";
import { useCreatePipeline, useWorkflowTemplates } from "../hooks/use-devfactory";
import { useRepositoryLinks } from "@/features/repositories/hooks/use-repository-links";
import { useWorkspace } from "@/features/workspaces/workspace-context";
import type { ValidationMode } from "../types";
import { getErrorMessage } from "../utils/get-error-message";
import {
  LLMSelectionFields,
  llmProviders,
  reasoningEfforts
} from "@/features/chat/components/llm-selection-fields";

const createPipelineSchema = z.object({
  workflow_template: z.string().min(1, "Please select a workflow template"),
  prompt: z.string().min(10, "Prompt must be at least 10 characters"),
  validation_mode: z.enum(["YOLO", "YOLO_LIGHT", "VALIDATION"]),
  repository_id: z.string().min(1, "Please select a repository"),
  project_branch: z.string().min(1, "Branch name is required"),
  llmProvider: z.union([z.literal(""), z.enum(llmProviders)]),
  llmModel: z.string().max(120, "Model is too long").optional(),
  reasoningEffort: z.enum(reasoningEfforts).default("high"),
  reasoningCheck: z.boolean().default(true)
}).superRefine((data, ctx) => {
  if (data.llmModel?.trim() && !data.llmProvider) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: ["llmProvider"],
      message: "Select a provider to set a model override"
    });
  }
});

type FormData = z.infer<typeof createPipelineSchema>;

interface CreatePipelineDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSuccess?: (requestId: string) => void;
}

export function CreatePipelineDialog({ open, onOpenChange, onSuccess }: CreatePipelineDialogProps) {
  const [attachments, setAttachments] = useState<File[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const { activeWorkspace } = useWorkspace();
  const { data: workflows, isLoading: workflowsLoading } = useWorkflowTemplates();
  const { data: repositories, isLoading: repositoriesLoading } = useRepositoryLinks(activeWorkspace?.uid);
  const createMutation = useCreatePipeline();
  const attachmentsEnabled = import.meta.env.VITE_ENABLE_PIPELINE_ATTACHMENTS === "true";

  const {
    register,
    handleSubmit,
    formState: { errors },
    setValue,
    watch,
    reset,
    control
  } = useForm<FormData>({
    resolver: zodResolver(createPipelineSchema),
    defaultValues: {
      validation_mode: "YOLO_LIGHT",
      project_branch: "main",
      llmProvider: "",
      llmModel: "",
      reasoningEffort: "high",
      reasoningCheck: true
    }
  });

  const selectedWorkflow = watch("workflow_template");
  const selectedValidationMode = watch("validation_mode");
  const selectedRepositoryId = watch("repository_id");

  // Filter repositories based on search query
  const filteredRepositories = useMemo(() => {
    if (!repositories) return [];
    if (!searchQuery) return repositories;

    const query = searchQuery.toLowerCase();
    return repositories.filter(repo =>
      repo.repository.toLowerCase().includes(query) ||
      repo.provider.toLowerCase().includes(query)
    );
  }, [repositories, searchQuery]);

  // Get selected repository details
  const selectedRepository = useMemo(() => {
    if (!selectedRepositoryId || !repositories) return null;
    return repositories.find(r => r.id === selectedRepositoryId);
  }, [selectedRepositoryId, repositories]);

  const onSubmit = async (data: FormData) => {
    try {
      // Get the repository URL from the selected repository
      if (!selectedRepository) {
        toast.error("Repository not found", {
          description: "Please select a valid repository"
        });
        return;
      }

      // Construct the repository URL
      const rawRepository = selectedRepository.repository.trim();
      const baseUrl = (selectedRepository.base_url || "https://github.com").replace(/\/$/, "");
      let repoUrl = rawRepository;
      const hasScheme = /^https?:\/\//i.test(rawRepository);
      if (!hasScheme) {
        const cleanedRepo = rawRepository.replace(/^\/+/, "");
        const hostSegment = cleanedRepo.split("/")[0] || "";
        if (hostSegment.includes(".") || hostSegment.includes(":")) {
          let scheme = "https";
          try {
            scheme = new URL(baseUrl).protocol.replace(":", "") || scheme;
          } catch {
            // Keep https fallback when base URL is not parseable.
          }
          repoUrl = `${scheme}://${cleanedRepo}`;
        } else {
          repoUrl = `${baseUrl}/${cleanedRepo}`;
        }
      }
      if (!repoUrl.endsWith(".git")) {
        repoUrl = `${repoUrl}.git`;
      }

      const llmProvider = data.llmProvider || undefined;
      const llmModel = data.llmModel?.trim() || undefined;
      const reasoningEffort = data.reasoningEffort;
      const reasoningCheck = data.reasoningCheck;
      const shouldSendReasoning = Boolean(llmProvider && reasoningCheck);

      const result = await createMutation.mutateAsync({
        workflow_template: data.workflow_template,
        prompt: data.prompt,
        validation_mode: data.validation_mode,
        project_repository: repoUrl,
        project_branch: data.project_branch,
        workspace_uid: activeWorkspace?.uid, // Use active workspace for scoping
        attachments,
        ...(llmProvider ? { llmProvider } : {}),
        ...(llmProvider && llmModel ? { llmModel } : {}),
        ...(shouldSendReasoning ? { reasoningEffort } : {}),
        ...(llmProvider === "ollama" ? { reasoningCheck } : {})
      });

      toast.success("Pipeline created successfully!", {
        description: `Request ID: ${result.request_id}`
      });

      // Reset form
      reset();
      setAttachments([]);
      onOpenChange(false);

      // Notify parent
      if (onSuccess) {
        onSuccess(result.request_id);
      }
    } catch (error: unknown) {
      console.error("Failed to create pipeline:", error);
      toast.error("Failed to create pipeline", {
        description: getErrorMessage(error)
      });
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      setAttachments(Array.from(e.target.files));
    }
  };

  const removeAttachment = (index: number) => {
    setAttachments((prev) => prev.filter((_, i) => i !== index));
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Create New Pipeline</DialogTitle>
          <DialogDescription>
            Start a new DevFactory pipeline to automate development tasks with AI agents.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
          {/* Workflow Template */}
          <div className="space-y-2">
            <Label htmlFor="workflow_template">Workflow Template *</Label>
            <Select
              value={selectedWorkflow}
              onValueChange={(value) => setValue("workflow_template", value, { shouldValidate: true })}
              disabled={workflowsLoading}
            >
              <SelectTrigger id="workflow_template">
                <SelectValue placeholder="Select a workflow template" />
              </SelectTrigger>
              <SelectContent>
                {workflows?.map((workflow) => (
                  <SelectItem key={workflow.id} value={workflow.name}>
                    <div>
                      <div className="font-medium">{workflow.name}</div>
                      <div className="text-xs text-muted-foreground">{workflow.description}</div>
                    </div>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {errors.workflow_template && (
              <p className="text-sm text-destructive">{errors.workflow_template.message}</p>
            )}
          </div>

          {/* Prompt */}
          <div className="space-y-2">
            <Label htmlFor="prompt">Prompt / Task Description *</Label>
            <Textarea
              id="prompt"
              {...register("prompt")}
              placeholder="Describe the task you want the AI agents to complete..."
              rows={4}
              className="resize-none"
            />
            {errors.prompt && <p className="text-sm text-destructive">{errors.prompt.message}</p>}
            <p className="text-xs text-muted-foreground">
              Be specific about what you want to achieve. The more detail you provide, the better the results.
            </p>
          </div>

          {/* Validation Mode */}
          <div className="space-y-2">
            <Label htmlFor="validation_mode">Validation Mode *</Label>
            <Select
              value={selectedValidationMode}
              onValueChange={(value) => setValue("validation_mode", value as ValidationMode, { shouldValidate: true })}
            >
              <SelectTrigger id="validation_mode">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="YOLO">
                  <div>
                    <div className="font-medium">YOLO (You Only Live Once)</div>
                    <div className="text-xs text-muted-foreground">No approvals, full automation</div>
                  </div>
                </SelectItem>
                <SelectItem value="YOLO_LIGHT">
                  <div>
                    <div className="font-medium">YOLO Light (Recommended)</div>
                    <div className="text-xs text-muted-foreground">Approval at critical steps only</div>
                  </div>
                </SelectItem>
                <SelectItem value="VALIDATION">
                  <div>
                    <div className="font-medium">Validation</div>
                    <div className="text-xs text-muted-foreground">Approval required at every step</div>
                  </div>
                </SelectItem>
              </SelectContent>
            </Select>
            {errors.validation_mode && (
              <p className="text-sm text-destructive">{errors.validation_mode.message}</p>
            )}
          </div>

          {/* LLM Settings */}
          <div className="space-y-2">
            <Label htmlFor="llm-provider">Model & Provider (Optional)</Label>
            <Controller
              name="llmProvider"
              control={control}
              render={({ field }) => (
                <LLMSelectionFields
                  provider={field.value}
                  onProviderChange={field.onChange}
                  model={watch("llmModel") || ""}
                  onModelChange={(val) => setValue("llmModel", val)}
                  reasoningCheck={watch("reasoningCheck")}
                  onReasoningCheckChange={(val) => setValue("reasoningCheck", val)}
                  reasoningEffort={watch("reasoningEffort")}
                  onReasoningEffortChange={(val) => setValue("reasoningEffort", val)}
                  disabled={createMutation.isPending}
                  compact
                />
              )}
            />
            <p className="text-xs text-muted-foreground">
              Optionally override the provider and model for all pipeline phases.
            </p>
            {errors.llmProvider && (
              <p className="text-sm text-destructive">{errors.llmProvider.message}</p>
            )}
            {errors.llmModel && (
              <p className="text-sm text-destructive">{errors.llmModel.message}</p>
            )}
          </div>

          {/* Repository */}
          <div className="space-y-2">
            <Label htmlFor="repository_id">Repository *</Label>
            {repositoriesLoading ? (
              <div className="flex items-center justify-center py-8">
                <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
              </div>
            ) : !repositories || repositories.length === 0 ? (
              <div className="rounded-lg border border-dashed border-muted p-4 text-center">
                <p className="text-sm text-muted-foreground mb-2">No repositories configured</p>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    onOpenChange(false);
                    window.location.href = "/app/repositories";
                  }}
                >
                  <ExternalLink className="h-4 w-4 mr-2" />
                  Go to Repositories
                </Button>
              </div>
            ) : (
              <>
                <div className="relative">
                  <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                  <Input
                    placeholder="Search repositories..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className="pl-9"
                  />
                </div>
                <Select
                  value={selectedRepositoryId}
                  onValueChange={(value) => setValue("repository_id", value, { shouldValidate: true })}
                >
                  <SelectTrigger id="repository_id">
                    <SelectValue placeholder="Select a repository" />
                  </SelectTrigger>
                  <SelectContent>
                    {filteredRepositories.length === 0 ? (
                      <div className="px-2 py-6 text-center text-sm text-muted-foreground">
                        No repositories match your search
                      </div>
                    ) : (
                      filteredRepositories.map((repo) => (
                        <SelectItem key={repo.id} value={repo.id}>
                          <div className="flex items-center gap-2">
                            <span className="text-xs text-muted-foreground uppercase">{repo.provider}</span>
                            <span className="font-mono text-sm">{repo.repository}</span>
                          </div>
                        </SelectItem>
                      ))
                    )}
                  </SelectContent>
                </Select>
                {selectedRepository && (
                  <p className="text-xs text-muted-foreground">
                    {selectedRepository.base_url || "https://github.com"}/{selectedRepository.repository}
                  </p>
                )}
              </>
            )}
            {errors.repository_id && (
              <p className="text-sm text-destructive">{errors.repository_id.message}</p>
            )}
          </div>

          {/* Branch */}
          <div className="space-y-2">
            <Label htmlFor="project_branch">Branch *</Label>
            <Input id="project_branch" {...register("project_branch")} placeholder="main" />
            {errors.project_branch && <p className="text-sm text-destructive">{errors.project_branch.message}</p>}
          </div>

          {/* Attachments - Disabled for V1 (backend doesn't support file uploads yet) */}
          {/* TODO: Re-enable in V1.1 when backend supports file uploads */}
          {attachmentsEnabled && (
            <div className="space-y-2">
              <Label htmlFor="attachments">Attachments (Optional)</Label>
              <div className="flex items-center gap-2">
                <Input
                  id="attachments"
                  type="file"
                  multiple
                  onChange={handleFileChange}
                  className="cursor-pointer"
                  accept=".md,.txt,.json,.yaml,.yml,.py,.ts,.tsx,.js,.jsx"
                />
                <Button type="button" variant="outline" size="sm" onClick={() => document.getElementById("attachments")?.click()}>
                  <Upload className="h-4 w-4 mr-2" />
                  Browse
                </Button>
              </div>
              {attachments.length > 0 && (
                <div className="space-y-1 mt-2">
                  {attachments.map((file, index) => (
                    <div
                      key={index}
                      className="flex items-center justify-between rounded-md bg-muted/30 px-3 py-2 text-sm"
                    >
                      <span className="truncate">{file.name}</span>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => removeAttachment(index)}
                        className="h-6 w-6 p-0"
                      >
                        <X className="h-4 w-4" />
                      </Button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)} disabled={createMutation.isPending}>
              Cancel
            </Button>
            <Button type="submit" disabled={createMutation.isPending}>
              {createMutation.isPending && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
              Create Pipeline
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
