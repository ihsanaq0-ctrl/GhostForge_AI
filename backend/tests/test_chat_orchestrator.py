import pytest
from unittest.mock import AsyncMock

from app.agents.chat_orchestrator_agent import ChatOrchestratorAgent

@pytest.mark.asyncio
async def test_handle_list_agents_returns_string():
    """Regression test for missing await on agent_registry.list_agents()."""
    agent = ChatOrchestratorAgent()

    # Mock the agent registry to avoid dependency on a running instance
    agent.agent_registry = AsyncMock()
    agent.agent_registry.list_agents.return_value = []

    # Mock the _list_tools method
    agent._list_tools = AsyncMock(return_value="mock_tool_list")

    # Call the method
    result = await agent._handle_list_agents()

    # Assert that the result is a string, not a coroutine or other object
    assert isinstance(result, str)
    assert "Agents Registered" in result
    assert "mock_tool_list" in result

    # Ensure the mocked method was awaited
    agent.agent_registry.list_agents.assert_awaited_once()
    agent._list_tools.assert_awaited_once()
