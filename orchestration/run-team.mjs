// npm i @cline/sdk ; configure LiteLLM via env:
// LITELLM_BASE_URL=http://localhost:4000/v1  LITELLM_API_KEY=sk-...  MODEL_PM=...
import { ClineCore } from "@cline/sdk";

const core = await ClineCore.create({ clientName: "flow2-harness" });
const session = await core.start({
  prompt: `You are the PM coordinator for flow-bt. Read .clinerules/40-pm.md,
    .clinerules/01-workflow.md and docs/TASKS.md. Spawn researcher, coder and
    reviewer teammates per the role files and drive the next todo tasks.`,
  config: {
    providerId: "openai-compatible",
    baseUrl: process.env.LITELLM_BASE_URL,
    apiKey: process.env.LITELLM_API_KEY,
    modelId: process.env.MODEL_PM,
    cwd: process.cwd(),
    workspaceRoot: process.cwd(),
    enableAgentTeams: true,
    teamName: "flow2",
    // per-teammate model overrides via their role files / LiteLLM routing
  },
});
console.log("session:", session.id); // resume later with cline --id <id>
