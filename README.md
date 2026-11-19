# DeepAgents Open Lovable

An open-source AI-powered frontend development platform built on [DeepAgents](https://github.com/langchain-ai/deepagents) and LangGraph. Generate complete React applications through natural language conversations.

Created and maintained by [Emanuele Ielo](https://github.com/emanueleielo) ([LinkedIn](https://www.linkedin.com/in/emanuele-ielo/)), AI Engineer and Forward Deployed Engineer based in Rome, Italy. Also the author of [CianaParrot](https://github.com/emanueleielo/ciana-parrot), [compact-middleware](https://github.com/emanueleielo/compact-middleware) and [advisor-middleware](https://github.com/emanueleielo/advisor-middleware).

## Overview

This platform enables you to build frontend applications by simply describing what you want. The AI agent understands modern web development best practices and generates production-ready code using React, Next.js, Tailwind CSS, and shadcn/ui.

### Key Features

- **Conversational UI Development** - Describe your app in plain English and watch it come to life
- **Live Preview** - Each finished change is deployed to a Vercel preview URL and shown in the app (requires `VERCEL_API_TOKEN`)
- **File System Management** - Browse, edit, and manage generated files through an intuitive interface
- **Sub-Agent Architecture** - Specialized agents for design and image research work alongside the main agent
- **Vercel Deploy** - One-click deployment to Vercel for instant preview URLs

## Screenshots

### Starting a New Project

![Starting a chat with a prompt](images/img.png)

Begin by describing your application in natural language. The agent understands your requirements and starts planning the implementation.

### Live Development in Progress

![CodeCraft website in development](images/img_1.png)

Watch as the agent works on your project. This example shows the "CodeCraft" website being built with real-time task tracking and progress updates.

### Sub-Agent Architecture in Action

![Designer sub-agent at work](images/img_2.png)

Specialized sub-agents handle specific tasks. Here, the **designer** sub-agent is creating files while you can see the filesystem structure being built in real-time.

### Final Result

![CodeCraft website final result](images/img_3.png)

The completed application preview. From concept to working website through simple conversation.

## Architecture

```
deepagents-open-lovable/
├── agent/                    # Python backend (LangGraph)
│   ├── src/
│   │   ├── agent.py         # Main agent configuration
│   │   ├── prompts.py       # System prompts
│   │   ├── tools.py         # Custom tools
│   │   ├── subagents.py     # Designer & image researcher
│   │   └── skills/          # Skill definitions
│   └── langgraph.json       # LangGraph configuration
└── gui/                      # React/Vite frontend
    └── src/
        ├── components/      # UI components
        ├── hooks/           # Custom React hooks
        ├── pages/           # Route components
        └── api/             # Vercel deployment client
```

## Quick Start

### Prerequisites

- Python 3.11+
- Node.js 20+
- An Anthropic API key

### 1. Clone the Repository

```bash
git clone https://github.com/emanueleielo/deepagents-open-lovable.git
cd deepagents-open-lovable
```

### 2. Set Up the Agent (Backend)

```bash
cd agent

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies (requirements-dev.txt adds the `langgraph` CLI and pytest)
pip install -r requirements-dev.txt

# Configure environment
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY
```

### 3. Set Up the GUI (Frontend)

```bash
cd ../gui

# Install dependencies
npm install

# Configure environment (optional)
cp .env.example .env
```

### 4. Start the Development Servers

**Terminal 1 - Backend:**
```bash
cd agent
langgraph dev
# Runs at http://localhost:2024
```

**Terminal 2 - Frontend:**
```bash
cd gui
npm run dev
# Runs at http://localhost:5173
```

Open your browser to `http://localhost:5173` and start building!

## Configuration

### Agent Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `ANTHROPIC_API_KEY` | Yes | Your Anthropic API key |
| `MODEL` | No | Model to use (default: `anthropic:claude-sonnet-4-5-20250929`) |
| `TAVILY_API_KEY` | No | Tavily API key for web search |
| `AGENT_ALLOW_PRIVATE_URLS` | No | Set to `1` to let `http_request`/`fetch_url` reach localhost/LAN addresses (blocked by default) |
| `LANGGRAPH_ALLOWED_ORIGINS` | No | Extra comma-separated browser origins allowed to call the agent API (the GUI on `localhost:5173` is allowed by default) |

Providers other than Anthropic need their LangChain integration installed, e.g. `pip install langchain-openai` for `MODEL=openai:gpt-4o`.

### GUI Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `VITE_API_URL` | No | LangGraph API URL (default: `http://localhost:2024`) |
| `VERCEL_API_TOKEN` | No | Vercel token for preview deployments. Without it the Preview tab cannot render the app |
| `VERCEL_TEAM_ID` | No | Deploy to a Vercel team instead of the personal account |

The Vercel token stays on the Vite dev server: the browser calls `/vercel-api/*`, and the proxy attaches the token and only forwards the deployment endpoints the app uses. After each deployment the app also tries to assign a public `preview-<timestamp>.vercel.app` alias, so anyone with the URL can open the preview.

## Tech Stack

**Backend:**
- Python 3.11+
- [DeepAgents](https://github.com/langchain-ai/deepagents) - AI agent framework
- [LangGraph](https://github.com/langchain-ai/langgraph) - Stateful agent orchestration
- [LangChain](https://github.com/langchain-ai/langchain) - LLM tooling
- Claude (Anthropic) - Language model

**Frontend:**
- React 18 + TypeScript
- Vite - Build tool
- Tailwind CSS - Styling
- [Vercel](https://vercel.com/docs/rest-api) - Preview deployments
- react-router-dom - Routing

## Development

### Adding Custom Tools

Create new tools in `agent/src/tools.py` and add them to the `tools` list in `agent/src/agent.py`:

```python
from langchain_core.tools import tool

@tool
def my_custom_tool(param: str) -> str:
    """Tool description for the agent."""
    return f"Result: {param}"
```

### Adding Sub-Agents

Define sub-agents in `agent/src/subagents.py`:

```python
subagents = [
    {
        "name": "my-agent",
        "description": "What this agent does",
        "system_prompt": "System prompt for the agent",
        # Optional. If present it replaces the main agent's tools for this
        # sub-agent ([] means no custom tools); omit it to inherit them.
        "tools": [my_custom_tool],
    }
]
```

### Adding Skills

Create skill files in `agent/skills/<skill-name>/SKILL.md`. The YAML frontmatter with `name` and `description` is required; files without it are ignored:

```markdown
---
name: skill-name
description: One line telling the agent when this skill applies
---

# Skill Name

Description of what this skill does.

## Instructions

Step-by-step instructions for the agent.
```

### Running Tests

```bash
cd agent && pytest
cd gui && npm test && npm run lint && npm run build
```

## Security Notes

This is a local development tool. Keep both servers on localhost.

- **`build_app` runs `npm install` and `npm run build` on the machine that hosts the agent**, against a `package.json` and config files written by the model. Install scripts are disabled and API keys are removed from the environment, but the build itself (for example `next.config.js`) is still model-written code. The model reads untrusted web pages, so treat this as running untrusted code: use a container or VM if that matters to you.
- `langgraph dev` has no user authentication. `agent/src/auth.py` only rejects browser requests from origins other than the GUI. Add real authentication before exposing the API on a network.
- `http_request` and `fetch_url` refuse private, loopback and link-local addresses to limit SSRF from prompt injection. DNS rebinding between the check and the connection is not prevented.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## License

This project is open source. See the individual components for their respective licenses.

## Acknowledgments

- [LangChain](https://langchain.com/) for the amazing AI tooling
- [Anthropic](https://anthropic.com/) for Claude
- [DeepAgents](https://github.com/langchain-ai/deepagents) for the agent framework
