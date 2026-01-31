"""
Verifiable Execution Sandbox for Agent Collaboration Protocol

Provides isolated Docker-based task execution with:
- Resource limits (CPU, memory, timeout)
- Input/output validation
- Execution logging for audit
- Sandboxed environment per task
"""

import docker
import tempfile
import os
import json
import hashlib
import shutil
from datetime import datetime
from typing import Dict, List, Optional, Any, Callable
from pydantic import BaseModel, Field
from enum import Enum
import uuid
import asyncio
import subprocess


class SandboxStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    RESOURCE_LIMIT = "resource_limit"


class ResourceLimits(BaseModel):
    """Resource limits for sandbox execution"""
    cpu_count: float = Field(default=1.0, ge=0.1, le=8.0)
    memory_mb: int = Field(default=512, ge=64, le=8192)
    timeout_seconds: int = Field(default=300, ge=10, le=3600)
    network_disabled: bool = True
    max_output_size_mb: int = Field(default=10, ge=1, le=100)
    disk_mb: int = Field(default=100, ge=10, le=1000)


class SandboxInput(BaseModel):
    """Input for sandbox execution"""
    code: Optional[str] = None  # Python/Shell code to execute
    command: Optional[List[str]] = None  # Command to run
    files: Dict[str, str] = Field(default_factory=dict)  # filename -> content
    environment: Dict[str, str] = Field(default_factory=dict)
    input_data: Optional[Dict[str, Any]] = None  # Structured input data


class SandboxOutput(BaseModel):
    """Output from sandbox execution"""
    stdout: str
    stderr: str
    exit_code: int
    output_files: Dict[str, str] = Field(default_factory=dict)
    output_data: Optional[Dict[str, Any]] = None
    execution_time_seconds: float
    resource_usage: Dict[str, Any] = Field(default_factory=dict)


class ExecutionLog(BaseModel):
    """Audit log for sandbox execution"""
    execution_id: str
    task_id: Optional[str] = None
    agent_id: Optional[str] = None
    status: SandboxStatus
    input_hash: str  # SHA256 hash of input for verification
    output_hash: Optional[str] = None  # SHA256 hash of output
    started_at: datetime
    completed_at: Optional[datetime] = None
    resource_limits: ResourceLimits
    resource_usage: Dict[str, Any] = Field(default_factory=dict)
    container_id: Optional[str] = None
    image_used: str
    error_message: Optional[str] = None
    validation_results: Dict[str, Any] = Field(default_factory=dict)


class ValidationRule(BaseModel):
    """Validation rule for input/output"""
    name: str
    rule_type: str  # "required_field", "max_size", "pattern", "custom"
    config: Dict[str, Any]
    error_message: str


class SandboxConfig(BaseModel):
    """Configuration for sandbox execution"""
    image: str = "python:3.11-slim"  # Docker image to use
    working_dir: str = "/workspace"
    resource_limits: ResourceLimits = Field(default_factory=ResourceLimits)
    input_validators: List[ValidationRule] = Field(default_factory=list)
    output_validators: List[ValidationRule] = Field(default_factory=list)
    allow_network: bool = False
    allowed_packages: List[str] = Field(default_factory=list)  # pip packages to pre-install
    entrypoint: Optional[str] = None


class SandboxResult(BaseModel):
    """Complete result of sandbox execution"""
    execution_id: str
    task_id: Optional[str]
    status: SandboxStatus
    input: SandboxInput
    output: Optional[SandboxOutput]
    log: ExecutionLog
    verification_hash: str  # For integrity verification


class SandboxManager:
    """Manages isolated Docker-based task execution"""
    
    def __init__(self):
        self._client: Optional[docker.DockerClient] = None
        self._logs: Dict[str, ExecutionLog] = {}
        self._results: Dict[str, SandboxResult] = {}
        self._custom_validators: Dict[str, Callable] = {}
        
    def _get_client(self) -> docker.DockerClient:
        """Get or create Docker client"""
        if self._client is None:
            try:
                self._client = docker.from_env()
            except Exception as e:
                raise RuntimeError(f"Failed to connect to Docker: {e}")
        return self._client
    
    def _compute_hash(self, data: Any) -> str:
        """Compute SHA256 hash of data for verification"""
        if isinstance(data, str):
            data_bytes = data.encode()
        elif isinstance(data, bytes):
            data_bytes = data
        else:
            data_bytes = json.dumps(data, sort_keys=True).encode()
        return hashlib.sha256(data_bytes).hexdigest()
    
    def _validate_input(self, input_data: SandboxInput, 
                        validators: List[ValidationRule]) -> Dict[str, Any]:
        """Validate input against rules"""
        results = {"valid": True, "errors": [], "warnings": []}
        
        for rule in validators:
            try:
                if rule.rule_type == "required_field":
                    field = rule.config.get("field")
                    if field and not getattr(input_data, field, None):
                        results["errors"].append(rule.error_message)
                
                elif rule.rule_type == "max_code_size":
                    max_chars = rule.config.get("max_chars", 10000)
                    if input_data.code and len(input_data.code) > max_chars:
                        results["errors"].append(rule.error_message)
                
                elif rule.rule_type == "max_files":
                    max_files = rule.config.get("max_files", 10)
                    if len(input_data.files) > max_files:
                        results["errors"].append(rule.error_message)
                
                elif rule.rule_type == "max_file_size":
                    max_size = rule.config.get("max_size", 1024 * 1024)  # 1MB default
                    for filename, content in input_data.files.items():
                        if len(content.encode()) > max_size:
                            results["errors"].append(f"{rule.error_message}: {filename}")
                
                elif rule.rule_type == "custom" and rule.name in self._custom_validators:
                    validator = self._custom_validators[rule.name]
                    if not validator(input_data, rule.config):
                        results["errors"].append(rule.error_message)
                        
            except Exception as e:
                results["warnings"].append(f"Validation error in {rule.name}: {e}")
        
        results["valid"] = len(results["errors"]) == 0
        return results
    
    def _validate_output(self, output: SandboxOutput,
                         validators: List[ValidationRule]) -> Dict[str, Any]:
        """Validate output against rules"""
        results = {"valid": True, "errors": [], "warnings": []}
        
        for rule in validators:
            try:
                if rule.rule_type == "max_output_size":
                    max_size = rule.config.get("max_size", 10 * 1024 * 1024)  # 10MB
                    total_size = len(output.stdout.encode()) + len(output.stderr.encode())
                    if total_size > max_size:
                        results["errors"].append(rule.error_message)
                
                elif rule.rule_type == "required_exit_code":
                    allowed_codes = rule.config.get("codes", [0])
                    if output.exit_code not in allowed_codes:
                        results["errors"].append(rule.error_message)
                
                elif rule.rule_type == "no_stderr":
                    if output.stderr.strip():
                        results["errors"].append(rule.error_message)
                
                elif rule.rule_type == "custom" and rule.name in self._custom_validators:
                    validator = self._custom_validators[rule.name]
                    if not validator(output, rule.config):
                        results["errors"].append(rule.error_message)
                        
            except Exception as e:
                results["warnings"].append(f"Validation error in {rule.name}: {e}")
        
        results["valid"] = len(results["errors"]) == 0
        return results
    
    async def execute(self,
                      task_id: Optional[str],
                      agent_id: Optional[str],
                      input_data: SandboxInput,
                      config: SandboxConfig) -> SandboxResult:
        """Execute code in isolated Docker container"""
        
        execution_id = str(uuid.uuid4())
        started_at = datetime.utcnow()
        
        # Validate input
        validation_results = self._validate_input(input_data, config.input_validators)
        
        # Create execution log
        log = ExecutionLog(
            execution_id=execution_id,
            task_id=task_id,
            agent_id=agent_id,
            status=SandboxStatus.PENDING,
            input_hash=self._compute_hash(input_data.json()),
            started_at=started_at,
            resource_limits=config.resource_limits,
            image_used=config.image,
            validation_results={"input": validation_results}
        )
        
        self._logs[execution_id] = log
        
        # If input validation failed, return early
        if not validation_results["valid"]:
            log.status = SandboxStatus.FAILED
            log.completed_at = datetime.utcnow()
            log.error_message = f"Input validation failed: {validation_results['errors']}"
            
            result = SandboxResult(
                execution_id=execution_id,
                task_id=task_id,
                status=SandboxStatus.FAILED,
                input=input_data,
                output=None,
                log=log,
                verification_hash=self._compute_hash(log.json())
            )
            self._results[execution_id] = result
            return result
        
        # Create temporary directory for execution
        temp_dir = tempfile.mkdtemp(prefix=f"acp_sandbox_{execution_id}_")
        
        try:
            # Write input files
            for filename, content in input_data.files.items():
                file_path = os.path.join(temp_dir, filename)
                os.makedirs(os.path.dirname(file_path), exist_ok=True)
                with open(file_path, 'w') as f:
                    f.write(content)
            
            # Write input data as JSON if provided
            if input_data.input_data:
                with open(os.path.join(temp_dir, 'input.json'), 'w') as f:
                    json.dump(input_data.input_data, f)
            
            # Determine command to run
            if input_data.code:
                # Write code to file
                code_file = os.path.join(temp_dir, 'main.py')
                with open(code_file, 'w') as f:
                    f.write(input_data.code)
                command = ["python", f"{config.working_dir}/main.py"]
            elif input_data.command:
                command = input_data.command
            else:
                raise ValueError("Either code or command must be provided")
            
            # Run in Docker
            log.status = SandboxStatus.RUNNING
            
            result = await self._run_container(
                execution_id=execution_id,
                temp_dir=temp_dir,
                command=command,
                config=config,
                environment=input_data.environment,
                input_data=input_data
            )
            
            return result
            
        except Exception as e:
            log.status = SandboxStatus.FAILED
            log.completed_at = datetime.utcnow()
            log.error_message = str(e)
            
            result = SandboxResult(
                execution_id=execution_id,
                task_id=task_id,
                status=SandboxStatus.FAILED,
                input=input_data,
                output=None,
                log=log,
                verification_hash=self._compute_hash(log.json())
            )
            self._results[execution_id] = result
            return result
            
        finally:
            # Cleanup temp directory
            try:
                shutil.rmtree(temp_dir, ignore_errors=True)
            except:
                pass
    
    async def _run_container(self,
                             execution_id: str,
                             temp_dir: str,
                             command: List[str],
                             config: SandboxConfig,
                             environment: Dict[str, str],
                             input_data: SandboxInput) -> SandboxResult:
        """Run Docker container with resource limits"""
        
        log = self._logs[execution_id]
        client = self._get_client()
        
        # Prepare container configuration
        container_config = {
            "image": config.image,
            "command": command,
            "volumes": {
                temp_dir: {"bind": config.working_dir, "mode": "rw"}
            },
            "working_dir": config.working_dir,
            "environment": environment,
            "network_disabled": not config.allow_network,
            "mem_limit": f"{config.resource_limits.memory_mb}m",
            "cpu_quota": int(config.resource_limits.cpu_count * 100000),
            "cpu_period": 100000,
            "detach": True,
            "stdout": True,
            "stderr": True,
        }
        
        if config.entrypoint:
            container_config["entrypoint"] = config.entrypoint
        
        # Run container with timeout
        container = None
        start_time = datetime.utcnow()
        
        try:
            container = client.containers.run(**container_config)
            log.container_id = container.id
            
            # Wait for completion with timeout
            timeout = config.resource_limits.timeout_seconds
            
            try:
                # Wait for container to finish
                result = container.wait(timeout=timeout)
                exit_code = result.get('StatusCode', -1)
                
                # Get logs
                stdout = container.logs(stdout=True, stderr=False).decode('utf-8', errors='replace')
                stderr = container.logs(stdout=False, stderr=True).decode('utf-8', errors='replace')
                
            except Exception as e:
                # Timeout or other error
                exit_code = -1
                stdout = ""
                stderr = f"Execution timed out or failed: {e}"
                log.status = SandboxStatus.TIMEOUT
                container.stop(force=True)
            
            # Collect output files
            output_files = {}
            output_data = None
            
            output_json_path = os.path.join(temp_dir, 'output.json')
            if os.path.exists(output_json_path):
                with open(output_json_path, 'r') as f:
                    try:
                        output_data = json.load(f)
                    except:
                        pass
            
            # Read all output files (excluding input files)
            input_filenames = set(input_data.files.keys()) | {'main.py', 'input.json'}
            for root, dirs, files in os.walk(temp_dir):
                for filename in files:
                    if filename not in input_filenames:
                        file_path = os.path.join(root, filename)
                        rel_path = os.path.relpath(file_path, temp_dir)
                        try:
                            with open(file_path, 'r') as f:
                                output_files[rel_path] = f.read()
                        except:
                            pass  # Skip binary files
            
            completed_at = datetime.utcnow()
            execution_time = (completed_at - start_time).total_seconds()
            
            # Create output object
            output = SandboxOutput(
                stdout=stdout[:config.resource_limits.max_output_size_mb * 1024 * 1024],  # Truncate if too large
                stderr=stderr[:config.resource_limits.max_output_size_mb * 1024 * 1024],
                exit_code=exit_code,
                output_files=output_files,
                output_data=output_data,
                execution_time_seconds=execution_time,
                resource_usage={
                    "cpu_seconds": execution_time * config.resource_limits.cpu_count,
                    "memory_mb": config.resource_limits.memory_mb,
                }
            )
            
            # Validate output
            output_validation = self._validate_output(output, config.output_validators)
            log.validation_results["output"] = output_validation
            
            # Determine final status
            if log.status == SandboxStatus.TIMEOUT:
                final_status = SandboxStatus.TIMEOUT
            elif exit_code != 0:
                final_status = SandboxStatus.FAILED
            elif not output_validation["valid"]:
                final_status = SandboxStatus.FAILED
                log.error_message = f"Output validation failed: {output_validation['errors']}"
            else:
                final_status = SandboxStatus.COMPLETED
            
            # Update log
            log.status = final_status
            log.completed_at = completed_at
            log.output_hash = self._compute_hash(output.json())
            log.resource_usage = output.resource_usage
            
            result = SandboxResult(
                execution_id=execution_id,
                task_id=log.task_id,
                status=final_status,
                input=input_data,
                output=output,
                log=log,
                verification_hash=self._compute_hash(log.json())
            )
            
            self._results[execution_id] = result
            return result
            
        finally:
            if container:
                try:
                    container.remove(force=True)
                except:
                    pass
    
    def get_execution_log(self, execution_id: str) -> Optional[ExecutionLog]:
        """Get execution log by ID"""
        return self._logs.get(execution_id)
    
    def get_result(self, execution_id: str) -> Optional[SandboxResult]:
        """Get full execution result"""
        return self._results.get(execution_id)
    
    def list_executions(self, 
                        task_id: Optional[str] = None,
                        agent_id: Optional[str] = None,
                        status: Optional[SandboxStatus] = None) -> List[ExecutionLog]:
        """List execution logs with optional filters"""
        results = list(self._logs.values())
        
        if task_id:
            results = [r for r in results if r.task_id == task_id]
        if agent_id:
            results = [r for r in results if r.agent_id == agent_id]
        if status:
            results = [r for r in results if r.status == status]
        
        return sorted(results, key=lambda r: r.started_at, reverse=True)
    
    def verify_integrity(self, execution_id: str) -> Dict[str, Any]:
        """Verify the integrity of an execution record"""
        result = self._results.get(execution_id)
        if not result:
            return {"verified": False, "error": "Execution not found"}
        
        # Recompute hash
        current_hash = self._compute_hash(result.log.json())
        
        return {
            "verified": current_hash == result.verification_hash,
            "execution_id": execution_id,
            "stored_hash": result.verification_hash,
            "computed_hash": current_hash,
            "input_hash": result.log.input_hash,
            "output_hash": result.log.output_hash,
        }
    
    def register_validator(self, name: str, validator: Callable):
        """Register a custom validator function"""
        self._custom_validators[name] = validator
    
    def get_stats(self) -> Dict[str, Any]:
        """Get sandbox execution statistics"""
        all_logs = list(self._logs.values())
        
        return {
            "total_executions": len(all_logs),
            "completed": len([l for l in all_logs if l.status == SandboxStatus.COMPLETED]),
            "failed": len([l for l in all_logs if l.status == SandboxStatus.FAILED]),
            "timeouts": len([l for l in all_logs if l.status == SandboxStatus.TIMEOUT]),
            "resource_limits": len([l for l in all_logs if l.status == SandboxStatus.RESOURCE_LIMIT]),
        }


# Global sandbox manager instance
sandbox_manager = SandboxManager()


# Default validators
def default_validators() -> List[ValidationRule]:
    """Get default validation rules"""
    return [
        ValidationRule(
            name="max_code_size",
            rule_type="max_code_size",
            config={"max_chars": 50000},
            error_message="Code exceeds maximum size of 50000 characters"
        ),
        ValidationRule(
            name="max_files",
            rule_type="max_files",
            config={"max_files": 20},
            error_message="Too many input files (max 20)"
        ),
        ValidationRule(
            name="max_file_size",
            rule_type="max_file_size",
            config={"max_size": 1024 * 1024},  # 1MB
            error_message="File exceeds maximum size of 1MB"
        ),
        ValidationRule(
            name="max_output_size",
            rule_type="max_output_size",
            config={"max_size": 10 * 1024 * 1024},  # 10MB
            error_message="Output exceeds maximum size of 10MB"
        ),
    ]
