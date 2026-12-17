"""Operator API for region ownership and failover."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, require_principal_roles
from app.services.region_failover import region_failover_service as service

router = APIRouter(
    prefix="/api/regions",
    tags=["Multi-region failover"],
    dependencies=[Depends(require_principal_roles("commander", "admin"))],
)


def actor(principal: Principal):
    return principal.officer_id or principal.subject


class InitializeRequest(BaseModel):
    partition_id: str = Field(..., min_length=1, max_length=100)
    primary_region: str = Field(..., min_length=1, max_length=100)
    standby_region: str = Field(..., min_length=1, max_length=100)


class EpochRequest(BaseModel):
    expected_epoch: int = Field(..., ge=1)


class ReplicationRequest(EpochRequest):
    lag_ms: int = Field(..., ge=0)
    checkpoint: str = Field(..., max_length=128)


class OperationRequest(EpochRequest):
    operation_id: str = Field(..., min_length=1, max_length=128)
    payload: dict = Field(default_factory=dict)


class ConflictRequest(BaseModel):
    conflict_type: str = Field(..., min_length=1, max_length=50)
    details: dict = Field(default_factory=dict)


def invoke(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/initialize")
def initialize(body: InitializeRequest, principal: Principal = Depends(require_principal_roles("admin"))):
    return invoke(
        service.initialize,
        body.partition_id, body.primary_region, body.standby_region, actor(principal),
    )


@router.get("/{partition_id}")
def status(partition_id: str):
    return invoke(service.status, partition_id)


@router.post("/{partition_id}/prepare")
def prepare(partition_id: str, body: EpochRequest, principal: Principal = Depends(require_principal_roles("commander", "admin"))):
    return invoke(service.prepare, partition_id, body.expected_epoch, actor(principal))


@router.post("/{partition_id}/promote")
def promote(partition_id: str, body: EpochRequest, principal: Principal = Depends(require_principal_roles("commander", "admin"))):
    return invoke(service.promote, partition_id, body.expected_epoch, actor(principal))


@router.post("/{partition_id}/verify")
def verify(partition_id: str, body: EpochRequest, principal: Principal = Depends(require_principal_roles("commander", "admin"))):
    return invoke(service.verify, partition_id, body.expected_epoch, actor(principal))


@router.post("/{partition_id}/rollback")
def rollback(partition_id: str, body: EpochRequest, principal: Principal = Depends(require_principal_roles("commander", "admin"))):
    return invoke(service.rollback, partition_id, body.expected_epoch, actor(principal))


@router.put("/{partition_id}/replication")
def replication(partition_id: str, body: ReplicationRequest, principal: Principal = Depends(require_principal_roles("commander", "admin"))):
    return invoke(
        service.update_replication, partition_id, body.expected_epoch,
        body.lag_ms, body.checkpoint, actor(principal),
    )


@router.post("/{partition_id}/operations")
def accept_operation(partition_id: str, body: OperationRequest):
    return invoke(
        service.accept_operation, partition_id, body.expected_epoch,
        body.operation_id, body.payload,
    )


@router.post("/{partition_id}/conflicts")
def record_conflict(partition_id: str, body: ConflictRequest, principal: Principal = Depends(require_principal_roles("commander", "admin"))):
    return invoke(
        service.record_conflict, partition_id, body.conflict_type,
        body.details, actor(principal),
    )


@router.get("/{partition_id}/conflicts")
def conflicts(partition_id: str):
    return invoke(service.list_conflicts, partition_id)
