function clone(value) {
  return structuredClone(value);
}

export class InvestigationWorkflowStore {
  constructor() {
    this.workflows = new Map();
    this.executions = new Map();
    this.nextWorkflowId = 1;
    this.nextExecutionId = 1;
  }

  createWorkflow({ name, createdBy }) {
    if (!name?.trim()) throw new Error('Workflow name is required.');
    if (!createdBy?.trim()) throw new Error('Creator is required.');

    const workflow = {
      id: `WF-${this.nextWorkflowId++}`,
      name: name.trim(),
      created_by: createdBy,
      version: 1,
      status: 'draft',
      steps: [],
      created_at: new Date().toISOString(),
      published_at: null,
    };

    this.workflows.set(workflow.id, workflow);
    return clone(workflow);
  }

  addStep(workflowId, step) {
    const workflow = this.workflows.get(workflowId);

    if (!workflow) throw new Error('Workflow not found.');
    if (workflow.status !== 'draft') {
      throw new Error('Published workflows cannot be modified.');
    }
    if (!step?.title?.trim()) throw new Error('Step title is required.');
    if (!step?.assignee_role?.trim()) {
      throw new Error('Assignee role is required.');
    }

    const newStep = {
      id: `STEP-${workflow.steps.length + 1}`,
      order: workflow.steps.length + 1,
      title: step.title.trim(),
      assignee_role: step.assignee_role.trim(),
      required_fields: Array.isArray(step.required_fields)
        ? [...step.required_fields]
        : [],
      evidence_required: Boolean(step.evidence_required),
    };

    workflow.steps.push(newStep);
    return clone(newStep);
  }

  publishWorkflow(workflowId) {
    const workflow = this.workflows.get(workflowId);

    if (!workflow) throw new Error('Workflow not found.');
    if (workflow.status !== 'draft') {
      throw new Error('Only draft workflows can be published.');
    }
    if (workflow.steps.length === 0) {
      throw new Error('Add at least one step before publishing.');
    }

    workflow.status = 'published';
    workflow.published_at = new Date().toISOString();

    return clone(workflow);
  }

  startExecution(workflowId, incidentId) {
    const workflow = this.workflows.get(workflowId);

    if (!workflow || workflow.status !== 'published') {
      throw new Error('A published workflow is required.');
    }
    if (!incidentId?.trim()) throw new Error('Incident ID is required.');

    const execution = {
      id: `EXEC-${this.nextExecutionId++}`,
      incident_id: incidentId,
      workflow_id: workflow.id,
      workflow_version: workflow.version,
      workflow_snapshot: clone(workflow),
      current_step: 0,
      status: 'in_progress',
      history: [{
        action: 'EXECUTION_STARTED',
        timestamp: new Date().toISOString(),
        actor: 'system',
      }],
    };

    this.executions.set(execution.id, execution);
    return clone(execution);
  }

  completeStep(executionId, { actorRole, fields = {}, evidence = [] }) {
    const execution = this.executions.get(executionId);

    if (!execution) throw new Error('Execution not found.');
    if (execution.status !== 'in_progress') {
      throw new Error('Execution is not active.');
    }

    const step = execution.workflow_snapshot.steps[execution.current_step];

    if (!step) throw new Error('No pending workflow step.');
    if (actorRole !== step.assignee_role) {
      throw new Error('Role is not authorized for this step.');
    }

    const missingFields = step.required_fields.filter((field) => {
      const value = fields[field];
      return value === undefined || value === null || String(value).trim() === '';
    });

    if (missingFields.length > 0) {
      throw new Error(`Missing required fields: ${missingFields.join(', ')}`);
    }

    if (step.evidence_required && evidence.length === 0) {
      throw new Error('Evidence is required to complete this step.');
    }

    execution.history.push({
      action: 'STEP_COMPLETED',
      step_id: step.id,
      actor: actorRole,
      timestamp: new Date().toISOString(),
      fields: clone(fields),
      evidence_count: evidence.length,
    });

    execution.current_step += 1;

    if (execution.current_step >= execution.workflow_snapshot.steps.length) {
      execution.status = 'completed';
      execution.history.push({
        action: 'EXECUTION_COMPLETED',
        actor: actorRole,
        timestamp: new Date().toISOString(),
      });
    }

    return clone(execution);
  }

  getExecution(executionId) {
    const execution = this.executions.get(executionId);
    return execution ? clone(execution) : null;
  }
}
