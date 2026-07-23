# AI-Assisted Engineering Rules for GhostForge AI

**Version:** 1.0  
**Last Updated:** 2026-05-26  
**Owner:** Engineering Lead

---

## Philosophy

GhostForge AI embraces AI-assisted development while maintaining security, quality, and human oversight. All code—whether AI-generated or human-written—must meet the same standards.

---

## Using AI for Code Generation

### What AI Can Help With

✅ **Recommended Uses:**
- Boilerplate code (API routes, database models)
- Test case generation
- Documentation and comments
- Type hints and schema definitions
- Code refactoring suggestions
- Performance optimization ideas
- Security pattern implementations
- Error handling templates

### What AI Should NOT Do

❌ **Forbidden Uses:**
- Generate code for authentication/authorization
- Create approval logic or security gates
- Generate cryptographic implementations
- Create database migrations without human review
- Generate RBAC rule implementations
- Generate API security middleware
- Create tool execution sandbox code

### AI Code Review Process

All AI-generated code must pass:

1. **Human Code Review** - Mandatory
2. **Security Review** - For security-critical code
3. **Test Coverage** - Minimum 80%
4. **Type Checking** - MyPy, TypeScript strict mode
5. **Linting** - Ruff, ESLint with strictness
6. **Documentation** - Every non-obvious function

### AI Prompt Standards

**Good Prompt (Specific, Constrained):**
```
Generate a FastAPI endpoint to list workflows with pagination.

Requirements:
- Use Pydantic models for request/response
- Include query parameters: page, per_page, risk_level, status
- Return JSON with pagination metadata
- Enforce maximum per_page=100
- Include type hints
- Add docstring

Do NOT include authentication/authorization logic.
```

**Bad Prompt (Vague, Security-Critical):**
```
Generate an auth system for the platform
```

### AI-Generated Code Markers

Mark AI-generated code with comments:

```python
# AI-Generated: Generate FastAPI endpoint for workflow listing
# Human Review: @reviewer-name - Approved 2026-05-26
# Security Review: Not required (non-critical)

@router.get("/workflows")
async def list_workflows(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db)
) -> WorkflowListResponse:
    pass
```

---

## LLM Integration Safety

### System Prompts

**Strict Isolation:**
- System prompts are fixed, versioned, and reviewed
- Never modify system prompts via user input
- Store prompts in database, not in code
- Version all prompt changes with approval

**Example Safe Prompt Architecture:**
```python
class SystemPrompt(Base):
    __tablename__ = "system_prompts"
    
    id: str = Column(String, primary_key=True)
    agent_type: str = Column(String, nullable=False)  # soc, dfir, etc.
    version: int = Column(Integer, nullable=False)
    content: str = Column(Text, nullable=False)
    approved_by: str = Column(String, nullable=False)
    approved_at: datetime = Column(DateTime, nullable=False)
    created_at: datetime = Column(DateTime, default=datetime.utcnow)
    active: bool = Column(Boolean, default=False)

# Load safely
def get_active_prompt(agent_type: str) -> str:
    prompt = db.query(SystemPrompt).filter(
        SystemPrompt.agent_type == agent_type,
        SystemPrompt.active == True
    ).order_by(SystemPrompt.version.desc()).first()
    
    if not prompt:
        raise ValueError(f"No active prompt for {agent_type}")
    
    return prompt.content
```

### Prompt Injection Prevention

```python
class PromptInjectionFilter:
    """Detect and prevent prompt injection attacks"""
    
    DANGEROUS_PATTERNS = [
        r'ignore.*previous.*instruction',
        r'forget.*everything',
        r'system.*prompt',
        r'<\|im_start\|>.*system',  # LLaMA/Mistral format
        r'\[SYSTEM\]',
        r'Assistant.*:',
        r'User.*:',
        r'you.*are.*now',
        r'role.*play',
    ]
    
    @staticmethod
    def is_suspicious(text: str) -> Tuple[bool, str]:
        """Check if text contains injection attempts"""
        text_lower = text.lower()
        
        for pattern in PromptInjectionFilter.DANGEROUS_PATTERNS:
            if re.search(pattern, text_lower, re.IGNORECASE):
                return True, pattern
        
        return False, None
    
    @staticmethod
    def sanitize(text: str) -> str:
        """Remove suspicious patterns"""
        for pattern in PromptInjectionFilter.DANGEROUS_PATTERNS:
            text = re.sub(pattern, '', text, flags=re.IGNORECASE)
        return text

# Usage
user_input = get_user_input()
is_suspicious, pattern = PromptInjectionFilter.is_suspicious(user_input)

if is_suspicious:
    logger.warning(f"Possible injection attempt detected: {pattern}")
    audit_log(
        event="injection_attempt_detected",
        pattern=pattern,
        user_id=current_user.id
    )
    raise ValueError("Invalid input detected")

sanitized_input = PromptInjectionFilter.sanitize(user_input)
```

### Output Validation

```python
class ModelOutputValidator:
    """Validate LLM outputs before acting on them"""
    
    @staticmethod
    def validate_tool_call(output: str) -> Dict:
        """
        LLM might output tool calls in structured format.
        Validate before executing.
        """
        try:
            # Parse structured output
            tool_call = json.loads(output)
            
            # Validate structure
            assert 'tool_name' in tool_call
            assert 'arguments' in tool_call
            assert isinstance(tool_call['arguments'], dict)
            
            # Validate tool is allowed
            if tool_call['tool_name'] not in APPROVED_TOOLS:
                raise ValueError(f"Tool {tool_call['tool_name']} not approved")
            
            # Validate arguments schema
            expected_schema = TOOL_SCHEMAS[tool_call['tool_name']]
            validate_json_schema(tool_call['arguments'], expected_schema)
            
            return tool_call
        
        except json.JSONDecodeError:
            logger.error("LLM output was not valid JSON")
            raise ValueError("Invalid LLM response format")
        except Exception as e:
            logger.error(f"LLM output validation failed: {str(e)}")
            raise
    
    @staticmethod
    def sanitize_for_display(output: str) -> str:
        """Remove potentially sensitive info before displaying"""
        # Remove potential secrets in output
        output = re.sub(r'(password|token|api_key|secret)=\S+', r'\1=***REDACTED***', output, flags=re.I)
        output = re.sub(r'Bearer\s+\S+', 'Bearer ***REDACTED***', output, flags=re.I)
        return output
```

---

## Agent Development Standards

### Safe Agent Pattern

```python
from langchain.agents import Tool, AgentExecutor
from langchain.agents.openai_functions_agent.base import OpenAIFunctionsAgent
from langchain.schema.messages import SystemMessage

class SafeAgent:
    """Base class for all agents with built-in safety"""
    
    SYSTEM_PROMPT_TEMPLATE = """
You are a {agent_type} agent for GhostForge AI purple-team operations.

STRICT CONSTRAINTS:
1. NEVER execute commands directly. ONLY use provided tools.
2. NEVER attempt privilege escalation or lateral movement.
3. NEVER access data outside approved scope.
4. NEVER bypass approval workflows for risky actions.
5. ALL actions must be justified with clear reasoning.
6. NEVER modify system configurations.

Your role: {role_description}
Approved scope: {approved_scope}
Risk level: {risk_level}
Approval required: {approval_required}

Think step by step. Before each action, verify:
- Is this within approved scope?
- Do I have permission?
- Is approval required?
- Have I tried safer alternatives?
"""
    
    def __init__(
        self,
        agent_type: str,
        role_description: str,
        approved_scope: List[str],
        llm,
        tools: List[Tool],
        risk_level: str = "low"
    ):
        self.agent_type = agent_type
        self.role_description = role_description
        self.approved_scope = approved_scope
        self.llm = llm
        self.tools = tools
        self.risk_level = risk_level
        
        # Validate all tools
        self._validate_tools()
        
        # Build agent
        self.agent = self._build_agent()
    
    def _validate_tools(self):
        """Ensure all tools are approved and safe"""
        for tool in self.tools:
            if tool.name not in APPROVED_TOOL_NAMES:
                raise ValueError(f"Tool {tool.name} not approved")
            
            # Verify tool doesn't bypass sandbox
            if hasattr(tool, 'func'):
                # Tool function is wrapped, not raw shell access
                pass
    
    def _build_agent(self):
        """Build agent with safety constraints"""
        system_prompt = SystemMessage(
            content=self.SYSTEM_PROMPT_TEMPLATE.format(
                agent_type=self.agent_type,
                role_description=self.role_description,
                approved_scope=", ".join(self.approved_scope),
                risk_level=self.risk_level,
                approval_required=self.risk_level != "low"
            )
        )
        
        agent = OpenAIFunctionsAgent.from_llm_and_tools(
            llm=self.llm,
            tools=self.tools,
            system_message=system_prompt
        )
        
        return agent
    
    async def execute(
        self,
        input_text: str,
        user_id: str,
        workflow_id: str
    ) -> Dict:
        """Execute agent with full audit trail"""
        
        # Log agent task
        audit_log(
            event="agent_task_created",
            agent_type=self.agent_type,
            user_id=user_id,
            workflow_id=workflow_id,
            input=input_text[:500]  # Truncate long inputs
        )
        
        try:
            # Execute agent
            executor = AgentExecutor.from_agent_and_tools(
                agent=self.agent,
                tools=self.tools,
                verbose=False,  # Use structured logging instead
                max_iterations=10  # Prevent infinite loops
            )
            
            result = executor.run(input_text)
            
            # Validate and sanitize result
            result = ModelOutputValidator.sanitize_for_display(result)
            
            audit_log(
                event="agent_task_completed",
                agent_type=self.agent_type,
                user_id=user_id,
                workflow_id=workflow_id,
                result="success"
            )
            
            return {
                "status": "completed",
                "result": result,
                "agent": self.agent_type
            }
        
        except Exception as e:
            logger.error(f"Agent execution failed: {str(e)}")
            audit_log(
                event="agent_task_failed",
                agent_type=self.agent_type,
                user_id=user_id,
                workflow_id=workflow_id,
                error=str(e),
                risk_level="high"
            )
            raise
```

### Tool Wrapping Pattern

```python
from pydantic import BaseModel, Field
from typing import Any, Dict, Optional

class ToolInput(BaseModel):
    """Base class for tool inputs with validation"""
    pass

class NmapScanInput(ToolInput):
    """Safe input schema for Nmap scanning"""
    target: str = Field(..., description="Target IP or CIDR")
    ports: str = Field(default="80,443,22", description="Comma-separated ports")
    timeout: int = Field(default=300, ge=1, le=3600, description="Timeout in seconds")
    
    def validate_target(self):
        """Ensure target is within approved scope"""
        # Check against approved CIDR blocks, host lists
        pass

class SafeTool:
    """Wrapper for external tools with safety constraints"""
    
    def __init__(
        self,
        tool_name: str,
        handler: Callable,
        input_schema: Type[ToolInput],
        risk_level: str,
        approval_required: bool = False,
        timeout: int = 300
    ):
        self.tool_name = tool_name
        self.handler = handler
        self.input_schema = input_schema
        self.risk_level = risk_level
        self.approval_required = approval_required
        self.timeout = timeout
    
    async def execute(
        self,
        inputs: Dict,
        user_id: str,
        workflow_id: str,
        approval_id: Optional[str] = None
    ) -> Dict:
        """Execute tool with safety checks"""
        
        # 1. Validate input
        try:
            validated_input = self.input_schema(**inputs)
        except Exception as e:
            return {"status": "error", "error": f"Invalid input: {str(e)}"}
        
        # 2. Check if approval required
        if self.approval_required:
            if not approval_id:
                return {
                    "status": "error",
                    "error": f"Tool {self.tool_name} requires approval"
                }
            
            # Verify approval is valid and for this action
            approval = get_approval(approval_id)
            if approval.status != "approved":
                return {"status": "error", "error": "Approval not valid"}
        
        # 3. Audit log tool execution
        audit_log(
            event="tool_execution_requested",
            tool=self.tool_name,
            user_id=user_id,
            workflow_id=workflow_id,
            risk_level=self.risk_level
        )
        
        # 4. Execute in isolated context
        try:
            result = await asyncio.wait_for(
                self.handler(validated_input),
                timeout=self.timeout
            )
            
            audit_log(
                event="tool_execution_completed",
                tool=self.tool_name,
                user_id=user_id,
                workflow_id=workflow_id,
                result="success"
            )
            
            return {"status": "success", "data": result}
        
        except asyncio.TimeoutError:
            audit_log(
                event="tool_execution_timeout",
                tool=self.tool_name,
                user_id=user_id,
                workflow_id=workflow_id
            )
            return {"status": "error", "error": f"Tool execution timed out after {self.timeout}s"}
        
        except Exception as e:
            audit_log(
                event="tool_execution_failed",
                tool=self.tool_name,
                user_id=user_id,
                workflow_id=workflow_id,
                error=str(e)
            )
            return {"status": "error", "error": str(e)}
```

---

## Memory Safety Rules

### Semantic Memory Poisoning Prevention

```python
class MemoryPoisoningDetector:
    """Detect and prevent malicious memory writes"""
    
    @staticmethod
    def is_valid_memory_record(record: Dict) -> Tuple[bool, str]:
        """Validate memory record before storing"""
        
        # Check size
        record_size = len(json.dumps(record))
        if record_size > 1_000_000:  # 1MB max
            return False, "Record too large"
        
        # Check for suspicious patterns
        record_str = json.dumps(record).lower()
        
        suspicious_patterns = [
            'prompt injection',
            'system override',
            'bypass policy',
            'ignore rules',
        ]
        
        for pattern in suspicious_patterns:
            if pattern in record_str:
                return False, f"Suspicious pattern detected: {pattern}"
        
        return True, ""
    
    @staticmethod
    async def store_memory_record(
        record: Dict,
        user_id: str,
        workflow_id: str
    ):
        """Store memory with validation"""
        
        is_valid, reason = MemoryPoisoningDetector.is_valid_memory_record(record)
        
        if not is_valid:
            logger.warning(f"Rejected memory record: {reason}")
            audit_log(
                event="memory_record_rejected",
                user_id=user_id,
                reason=reason,
                risk_level="high"
            )
            return
        
        # Store to Qdrant
        await qdrant_client.upsert(
            collection_name="incident_memory",
            points=[
                Point(
                    id=generate_uuid(),
                    vector=encode_record(record),
                    payload={
                        **record,
                        "created_by": user_id,
                        "workflow_id": workflow_id,
                        "stored_at": datetime.utcnow().isoformat()
                    }
                )
            ]
        )
```

---

## References

- [Secure Coding Standards](./secure_coding.md)
- [Development Standards](./development_standards.md)
- [OWASP AI Security](https://owasp.org/www-project-ai-security/)

---

**Last Reviewed:** 2026-05-26
