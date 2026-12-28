import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { InvestigationWorkflowStore } from './investigationWorkflowStore.js';

describe('InvestigationWorkflowStore', () => {
  it('creates ordered steps and publishes a workflow', () => {
    const store = new InvestigationWorkflowStore();
    const workflow = store.createWorkflow({
      name: 'Cyber Fraud Investigation',
      createdBy: 'admin',
    });

    const first = store.addStep(workflow.id, {
      title: 'Collect initial complaint',
      assignee_role: 'Investigation Officer',
      required_fields: ['complaint_reference'],
      evidence_required: true,
    });

    const second = store.addStep(workflow.id, {
      title: 'Supervisor review',
      assignee_role: 'Supervisor',
    });

    assert.equal(first.order, 1);
    assert.equal(second.order, 2);

    const published = store.publishWorkflow(workflow.id);
    assert.equal(published.status, 'published');
    assert.equal(published.steps.length, 2);
  });

  it('prevents modification of a published workflow', () => {
    const store = new InvestigationWorkflowStore();
    const workflow = store.createWorkflow({
      name: 'Fraud Investigation',
      createdBy: 'admin',
    });

    store.addStep(workflow.id, {
      title: 'Collect evidence',
      assignee_role: 'Investigation Officer',
    });

    store.publishWorkflow(workflow.id);

    assert.throws(
      () => store.addStep(workflow.id, {
        title: 'Unauthorized modification',
        assignee_role: 'Supervisor',
      }),
      /cannot be modified/,
    );
  });

  it('preserves the published workflow snapshot for an execution', () => {
    const store = new InvestigationWorkflowStore();
    const workflow = store.createWorkflow({
      name: 'Investigation',
      createdBy: 'admin',
    });

    store.addStep(workflow.id, {
      title: 'Verify complaint',
      assignee_role: 'Investigation Officer',
    });

    store.publishWorkflow(workflow.id);

    const execution = store.startExecution(workflow.id, 'INC-100');

    assert.equal(execution.workflow_version, 1);
    assert.equal(execution.workflow_snapshot.steps.length, 1);
    assert.equal(execution.status, 'in_progress');
  });

  it('enforces assigned roles, mandatory fields and evidence', () => {
    const store = new InvestigationWorkflowStore();
    const workflow = store.createWorkflow({
      name: 'Evidence Investigation',
      createdBy: 'admin',
    });

    store.addStep(workflow.id, {
      title: 'Collect evidence',
      assignee_role: 'Investigation Officer',
      required_fields: ['case_reference'],
      evidence_required: true,
    });

    store.publishWorkflow(workflow.id);

    const execution = store.startExecution(workflow.id, 'INC-200');

    assert.throws(
      () => store.completeStep(execution.id, {
        actorRole: 'Supervisor',
        fields: { case_reference: 'CASE-1' },
        evidence: ['proof.pdf'],
      }),
      /not authorized/,
    );

    assert.throws(
      () => store.completeStep(execution.id, {
        actorRole: 'Investigation Officer',
        fields: {},
        evidence: ['proof.pdf'],
      }),
      /Missing required fields/,
    );

    assert.throws(
      () => store.completeStep(execution.id, {
        actorRole: 'Investigation Officer',
        fields: { case_reference: 'CASE-1' },
        evidence: [],
      }),
      /Evidence is required/,
    );
  });

  it('records step completion and finishes the execution', () => {
    const store = new InvestigationWorkflowStore();
    const workflow = store.createWorkflow({
      name: 'Basic Investigation',
      createdBy: 'admin',
    });

    store.addStep(workflow.id, {
      title: 'Verify report',
      assignee_role: 'Investigation Officer',
      required_fields: ['reference'],
    });

    store.publishWorkflow(workflow.id);

    const execution = store.startExecution(workflow.id, 'INC-300');

    const completed = store.completeStep(execution.id, {
      actorRole: 'Investigation Officer',
      fields: { reference: 'REF-300' },
    });

    assert.equal(completed.status, 'completed');
    assert.equal(completed.current_step, 1);
    assert.equal(completed.history.length, 3);
    assert.equal(completed.history[1].action, 'STEP_COMPLETED');
    assert.equal(completed.history[2].action, 'EXECUTION_COMPLETED');
  });
});
