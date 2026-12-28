export interface QuizQuestion {
  id: string;
  question: string;
  /** Exactly four options. */
  options: string[];
  /** Zero-based index of the single correct option. */
  answer: number;
  explanation: string;
}

export interface QuizSet {
  id: string;
  title: string;
  questions: QuizQuestion[];
}

export const QUIZ_SETS: QuizSet[] = [
  {
    id: 'architecture',
    title: 'Platform architecture',
    questions: [
      {
        id: 'arch-1',
        question: 'Which component is the only one the browser talks to directly?',
        options: ['FastAPI API', 'PostgreSQL', 'The same-origin React UI served through the Vite proxy', 'OPA'],
        answer: 2,
        explanation: 'The browser talks to one origin. The UI proxies /v1 to FastAPI, so no provider keys or internal hosts reach the browser.',
      },
      {
        id: 'arch-2',
        question: 'In the request path, what comes immediately after the FastAPI API?',
        options: ['The MCP tool registry', 'The agent hub and runtime', 'PostgreSQL with pgvector', 'Redis'],
        answer: 1,
        explanation: 'FastAPI authenticates and authorises the request, then hands work to the agent hub and runtime, which runs the agent graph.',
      },
      {
        id: 'arch-3',
        question: 'Why does the platform use an LLM gateway instead of calling model providers directly from agents?',
        options: [
          'To remove the need for authentication',
          'To centralise routing, quotas, usage and cost recording across providers',
          'To store embeddings in the browser',
          'To replace PostgreSQL',
        ],
        answer: 1,
        explanation: 'The gateway is the single place for provider routing, budgets and usage accounting, so agents do not each implement them.',
      },
      {
        id: 'arch-4',
        question: 'Which store holds vectors for knowledge search in this project?',
        options: ['Redis', 'The browser sessionStorage', 'pgvector inside PostgreSQL 16', 'An OPA bundle'],
        answer: 2,
        explanation: 'pgvector adds vector types, cosine distance and HNSW indexes to PostgreSQL, so vectors sit beside the relational data.',
      },
      {
        id: 'arch-5',
        question: 'What is the role of Redis in this architecture?',
        options: [
          'Long-term storage of audit records',
          'Rate-limit counters and short-lived caches',
          'Running agent graphs',
          'Holding provider API keys',
        ],
        answer: 1,
        explanation: 'Redis holds fast, short-lived state such as rate-limit counters. Durable state lives in PostgreSQL.',
      },
      {
        id: 'arch-6',
        question: 'Which statement about the deployment model is correct?',
        options: [
          'Docker Compose is used in production and Azure only for storage',
          'Docker Compose runs the full stack locally with the same service names, and Azure Container Apps runs it in production',
          'Azure replaces the need for PostgreSQL',
          'There is no containerisation in this project',
        ],
        answer: 1,
        explanation: 'Compose runs PostgreSQL, Redis, OPA, the API and the UI locally. Production uses Azure Container Apps with Azure Database for PostgreSQL.',
      },
      {
        id: 'arch-7',
        question: 'Why does every API response carry an X-Trace-Id header and error bodies carry trace_id?',
        options: [
          'To count page views',
          'So an operator can correlate a user-visible error with logs and traces',
          'To encrypt the response',
          'To select the tenant',
        ],
        answer: 1,
        explanation: 'The trace id links the UI message, the audit entry, the OpenTelemetry trace and the server logs for one request.',
      },
    ],
  },
  {
    id: 'agents',
    title: 'Agents, LangGraph and Strands adapters',
    questions: [
      {
        id: 'agt-1',
        question: 'What is the main purpose of the Agent SDK contract in ch11-agent-runtime-sdk/agentic/agent_sdk/contracts.py?',
        options: [
          'To render the React pages',
          'To define one interface that LangGraph and Strands adapters both implement',
          'To store passwords',
          'To replace the database driver',
        ],
        answer: 1,
        explanation: 'The contract keeps the API independent of any single agent framework, so adapters can be swapped.',
      },
      {
        id: 'agt-2',
        question: 'In a LangGraph agent, what does a conditional edge decide?',
        options: [
          'Which CSS theme to load',
          'Which node runs next based on the current state, such as calling a tool or finishing',
          'Which tenant owns the data',
          'The database connection string',
        ],
        answer: 1,
        explanation: 'Conditional edges route on state. In these graphs they decide whether the model asked for a tool or the run should end.',
      },
      {
        id: 'agt-3',
        question: 'Why does the workflow agent use a checkpointer backed by PostgreSQL?',
        options: [
          'To cache images',
          'So a run can pause for approval or survive a restart and resume from a saved state',
          'To send emails',
          'To disable tenant isolation',
        ],
        answer: 1,
        explanation: 'Checkpoints persist graph state at node boundaries, which makes human pauses and crash recovery possible.',
      },
      {
        id: 'agt-4',
        question: 'What does the "supervisor pattern" mean in this project?',
        options: [
          'Each agent works alone with no coordination',
          'One coordinating agent plans work and hands sub-tasks to specialist agents',
          'A human approves every token',
          'The browser runs the model',
        ],
        answer: 1,
        explanation: 'A supervisor delegates through handoffs to specialists and merges their results, as in the workflow agent graph.',
      },
      {
        id: 'agt-5',
        question: 'Which event type tells the UI that a run has finished successfully?',
        options: ['run.started', 'tool.call.requested', 'run.succeeded', 'memory.recalled'],
        answer: 2,
        explanation: 'run.succeeded is terminal. Its data.output holds the answer and citations. The stream closes after it.',
      },
      {
        id: 'agt-6',
        question: 'What is the reason for keeping one file per agent (research_agent, workflow_agent, knowledge_assistant)?',
        options: [
          'Python requires it',
          'Each agent graph stays small and reviewable, and changes to one agent produce a small diff',
          'It removes the need for tests',
          'Files are encrypted individually',
        ],
        answer: 1,
        explanation: 'One file per agent keeps graphs focused and makes reviews and ownership clear.',
      },
      {
        id: 'agt-7',
        question: 'When an agent is created in the catalogue, what status does it start with?',
        options: ['active', 'draft', 'disabled', 'pending_approval'],
        answer: 1,
        explanation: 'New agents start as draft. They must be submitted, approved and published before the Playground will accept runs.',
      },
    ],
  },
  {
    id: 'mcp',
    title: 'MCP and tool registry',
    questions: [
      {
        id: 'mcp-1',
        question: 'What does MCP (Model Context Protocol) standardise?',
        options: [
          'How models are trained',
          'How models discover and call tools exposed by servers',
          'How browsers render pages',
          'How database indexes are built',
        ],
        answer: 1,
        explanation: 'MCP is an open protocol for tool discovery and invocation with typed schemas, so tools stay portable.',
      },
      {
        id: 'mcp-2',
        question: 'Which stage runs first when an agent calls a tool through the tool gateway?',
        options: ['Execute the tool', 'Write the audit record', 'Look up the tool in the registry', 'Request approval'],
        answer: 2,
        explanation: 'The gateway resolves the tool in the registry first, then checks the schema, policy, approval, execution and audit in order.',
      },
      {
        id: 'mcp-3',
        question: 'A tool has enabled set to false. What happens if an agent requests it?',
        options: [
          'It runs anyway because the agent asked',
          'It is refused, because only enabled tools can be invoked',
          'It runs in a sandbox with no output',
          'The browser runs it',
        ],
        answer: 1,
        explanation: 'Disabling a tool in the registry stops every invocation, regardless of what an agent requests.',
      },
      {
        id: 'mcp-4',
        question: 'What does the risk level on a tool (read_only, internal_write, external_write, destructive, financial) control?',
        options: [
          'The colour of the tool card only',
          'Whether an approval gate applies and how strictly policy is evaluated',
          'The database name',
          'The number of tokens in the prompt',
        ],
        answer: 1,
        explanation: 'Higher-risk tools require approval and stricter policy checks. Risk is a first-class part of the registry record.',
      },
      {
        id: 'mcp-5',
        question: 'Why does the registry record a trust_level (first_party, approved_third_party, untrusted)?',
        options: [
          'To decide the font size',
          'To let policy and operators treat tools from different sources with different caution',
          'To set the Azure region',
          'To rename the tool',
        ],
        answer: 1,
        explanation: 'Trust level tells the platform how much to rely on a tool server. Untrusted tools deserve tighter policy and network limits.',
      },
      {
        id: 'mcp-6',
        question: 'What is the purpose of network_allowlist on a tool?',
        options: [
          'It lists allowed user passwords',
          'It limits which hosts the tool may contact, reducing data exfiltration risk',
          'It sets the Docker port',
          'It stores the tool version',
        ],
        answer: 1,
        explanation: 'An allowlist restricts outbound network access to the hosts a tool needs, which limits what a compromised tool could reach.',
      },
      {
        id: 'mcp-7',
        question: 'Where can an operator see what the platform did when a tool was denied?',
        options: [
          'Nowhere, denials are not recorded',
          'In the tool invocations list, which records policy_decision_id and status denied',
          'In the browser cookie',
          'In the Dockerfile',
        ],
        answer: 1,
        explanation: 'Invocations record status and the policy decision id, so denied attempts are visible on MCP Tools and in audit.',
      },
    ],
  },
  {
    id: 'knowledge',
    title: 'Knowledge base, RAG and ingestion',
    questions: [
      {
        id: 'kb-1',
        question: 'What are the eight ingestion pipeline steps, in order?',
        options: [
          'upload, store, render, send, log, email, close, archive',
          'scan, parse, normalize, classify, chunk, embed, index, publish',
          'read, write, delete, sort, copy, move, link, tag',
          'split, merge, encode, decode, zip, sign, verify, ship',
        ],
        answer: 1,
        explanation: 'The pipeline is scan, parse, normalize, classify, chunk, embed, index and publish. The UI shows one chip per step.',
      },
      {
        id: 'kb-2',
        question: 'What does RAG (Retrieval-Augmented Generation) mean?',
        options: [
          'Random answer generation without sources',
          'Retrieve relevant chunks first, then answer from them with citations',
          'Rendering a PDF to an image',
          'A type of database replication',
        ],
        answer: 1,
        explanation: 'RAG grounds the answer in retrieved text, so the model can cite sources instead of relying on memory alone.',
      },
      {
        id: 'kb-3',
        question: 'Why does hybrid retrieval combine vector search with keyword search?',
        options: [
          'Vectors cannot be stored in PostgreSQL',
          'Vectors capture meaning while keywords catch exact terms, and fusing both improves recall',
          'Keywords are faster than any index',
          'To avoid computing embeddings',
        ],
        answer: 1,
        explanation: 'Meaning-based and exact-term matches fail in different cases. Combining them gives more reliable results.',
      },
      {
        id: 'kb-4',
        question: 'What does reciprocal rank fusion (RRF) do?',
        options: [
          'Encrypts the vector index',
          'Merges ranked lists by summing 1/(k + rank) for each item, without tuning score weights',
          'Splits a document into pages',
          'Deletes low-scoring chunks',
        ],
        answer: 1,
        explanation: 'RRF uses only rank positions, so cosine distances and text ranks can be merged without normalising their scales.',
      },
      {
        id: 'kb-5',
        question: 'Which distance metric do knowledge collections use in this project?',
        options: ['Euclidean', 'Manhattan', 'Cosine', 'Hamming'],
        answer: 2,
        explanation: 'Collections use cosine distance, which compares the direction of embeddings and is the usual choice for text.',
      },
      {
        id: 'kb-6',
        question: 'A user uploads the same file again. What should happen?',
        options: [
          'A second copy is stored with no check',
          'The existing document is returned, because the checksum already matches',
          'The upload is silently dropped with no response',
          'The collection is deleted',
        ],
        answer: 1,
        explanation: 'The SHA-256 checksum identifies duplicates, so the API returns the existing document with status 200 instead of creating another copy.',
      },
      {
        id: 'kb-7',
        question: 'What is a chunk, and why do we keep citation fields such as file name and page on it?',
        options: [
          'A chunk is a user session; the fields are for billing',
          'A chunk is a small embedded slice of a document; the metadata lets answers cite file#page',
          'A chunk is an OPA rule; the fields define permissions',
          'A chunk is a Docker layer; the fields set the port',
        ],
        answer: 1,
        explanation: 'Chunks are the unit of retrieval. Keeping file name and page with each chunk lets the answer cite its sources.',
      },
    ],
  },
  {
    id: 'security',
    title: 'Security, OPA policy and approvals',
    questions: [
      {
        id: 'sec-1',
        question: 'What is a policy decision point (PDP)?',
        options: [
          'The browser login form',
          'The component that answers allow or deny for a request; OPA plays this role here',
          'A PostgreSQL index',
          'A React hook',
        ],
        answer: 1,
        explanation: 'Enforcement points ask the decision point and obey the answer. OPA evaluates Rego policies before tool calls.',
      },
      {
        id: 'sec-2',
        question: 'Which principle says to grant only the permissions a principal needs for the task?',
        options: ['Least privilege', 'Eventual consistency', 'Blue-green deployment', 'Fan-out'],
        answer: 0,
        explanation: 'Least privilege limits blast radius. Permissions in the session and per-tool required_permissions both follow it.',
      },
      {
        id: 'sec-3',
        question: 'What is a human-in-the-loop approval in a run?',
        options: [
          'A person writes the prompt for the model',
          'The run pauses until a person approves or rejects a risky tool call',
          'A human reviews the React code at runtime',
          'The database is backed up by hand',
        ],
        answer: 1,
        explanation: 'The run enters waiting_approval, the request appears in the Approvals list, and execution continues only after a decision.',
      },
      {
        id: 'sec-4',
        question: 'What is an indirect prompt injection?',
        options: [
          'A user typing a question in capitals',
          'Instructions hidden in retrieved documents or tool output that try to hijack the model',
          'A slow network connection',
          'A password reset email',
        ],
        answer: 1,
        explanation: 'Attackers hide instructions in content the agent reads. The UI renders such content as plain text and labels it untrusted.',
      },
      {
        id: 'sec-5',
        question: 'Why does Agent Studio never render raw HTML from model output or documents?',
        options: [
          'HTML is too slow',
          'Rendering it could execute injected script in the browser (XSS), so content is shown as text',
          'React does not support HTML',
          'Tokens cannot contain angle brackets',
        ],
        answer: 1,
        explanation: 'Showing untrusted content as text prevents script injection. Citations and answers are escaped by React.',
      },
      {
        id: 'sec-6',
        question: 'Where should provider keys (for example the Azure OpenAI key) be stored?',
        options: [
          'In sessionStorage in the browser',
          'In the React bundle',
          'In a secrets store such as Azure Key Vault, read only by the backend',
          'In the README file',
        ],
        answer: 2,
        explanation: 'Secrets stay on the server side. The browser only holds the user bearer token, in sessionStorage.',
      },
      {
        id: 'sec-7',
        question: 'Which header must the browser send on every call except login and health checks?',
        options: [
          'X-Debug: true',
          'Authorization: Bearer <token>',
          'Cookie: session=0',
          'Accept-Language: en',
        ],
        answer: 1,
        explanation: 'The API expects a bearer JWT. A 401 response clears the session and returns the user to login.',
      },
    ],
  },
  {
    id: 'memory',
    title: 'Memory and governance',
    questions: [
      {
        id: 'mem-1',
        question: 'Which memory type holds the current run state and is discarded after the run?',
        options: ['Semantic', 'Procedural', 'Short-term', 'Episodic'],
        answer: 2,
        explanation: 'Short-term memory is the working context of the current run. It expires with the run.',
      },
      {
        id: 'mem-2',
        question: 'What does episodic memory store?',
        options: [
          'General facts such as the company holiday list',
          'Records of past events or interactions for a principal',
          'Step-by-step procedures to follow',
          'Docker image layers',
        ],
        answer: 1,
        explanation: 'Episodic memory records what happened before, such as earlier conversations, so the agent can refer back to them.',
      },
      {
        id: 'mem-3',
        question: 'Which memory type stores facts such as "customer X prefers email"?',
        options: ['Short-term', 'Semantic', 'Episodic', 'Procedural'],
        answer: 1,
        explanation: 'Semantic memory holds facts. The Memory page lets an operator store one with provenance (source and confidence).',
      },
      {
        id: 'mem-4',
        question: 'What is the purpose of the provenance field on a memory record?',
        options: [
          'To record the browser version',
          'To record where a memory came from and how confident the system is in it',
          'To set the memory expiry',
          'To choose the embedding model',
        ],
        answer: 1,
        explanation: 'Provenance keeps the source and confidence with the fact, so later decisions can weigh it appropriately.',
      },
      {
        id: 'mem-5',
        question: 'An operator needs to honour a data-erasure request for one principal. Which action is correct?',
        options: [
          'Disable tenant memory',
          'Delete the principal memory via DELETE /v1/memory/principals/{principal_id}',
          'Change the principal id to a random value',
          'Ask the model to forget it',
        ],
        answer: 1,
        explanation: 'The principal delete removes that principal memory. Export first if the request also needs a copy.',
      },
      {
        id: 'mem-6',
        question: 'What is the difference between tenant memory being disabled and deleting one principal memory?',
        options: [
          'There is no difference',
          'Disabling stops recall and writes for the whole tenant, while deleting removes one principal records',
          'Disabling deletes all audit logs',
          'Deleting changes the tenant quota',
        ],
        answer: 1,
        explanation: 'The tenant switch is a feature control. The principal delete is a data operation for a single person or service.',
      },
      {
        id: 'mem-7',
        question: 'Why is the audit log described as append-only?',
        options: [
          'Records can be edited freely by admins',
          'Entries are added but not changed or removed, so history stays trustworthy',
          'It is stored in the browser',
          'It is deleted each night',
        ],
        answer: 1,
        explanation: 'Append-only logs support investigations and compliance because past entries cannot be silently rewritten.',
      },
    ],
  },
  {
    id: 'observability',
    title: 'Observability, evaluation and release gates',
    questions: [
      {
        id: 'obs-1',
        question: 'What is an OpenTelemetry trace?',
        options: [
          'A type of CSS animation',
          'A tree of timed spans for one request across services, identified by a trace id',
          'A database backup file',
          'A list of user passwords',
        ],
        answer: 1,
        explanation: 'Spans for memory, knowledge, model, policy and tool steps form the waterfall shown for each run.',
      },
      {
        id: 'obs-2',
        question: 'In the trace waterfall, what does a bar that starts later on the timeline indicate?',
        options: [
          'It started later than the run origin',
          'It has a higher cost',
          'It has more tokens',
          'It failed',
        ],
        answer: 0,
        explanation: 'The start offset places each span on the shared timeline, so you can see sequencing and gaps between steps.',
      },
      {
        id: 'obs-3',
        question: 'What does an SLO (service level objective) express?',
        options: [
          'A target such as 95 percent of runs finishing within a latency budget',
          'The price of a model',
          'The name of a Docker network',
          'A CSS breakpoint',
        ],
        answer: 0,
        explanation: 'SLOs turn reliability and latency into measurable targets that drive alerts and release decisions.',
      },
      {
        id: 'obs-4',
        question: 'What is a golden dataset used for?',
        options: [
          'Storing gold payment tokens',
          'Regression testing agents against curated questions with expected behaviour',
          'Designing the logo',
          'Speeding up PostgreSQL',
        ],
        answer: 1,
        explanation: 'A versioned golden dataset is reused for every evaluation, so changes can be compared fairly over time.',
      },
      {
        id: 'obs-5',
        question: 'What does groundedness measure?',
        options: [
          'How fast the GPU runs',
          'How well an answer is supported by the retrieved sources',
          'How many tools were enabled',
          'The number of tenants',
        ],
        answer: 1,
        explanation: 'Groundedness penalises claims that the sources do not support, a key quality measure for RAG answers.',
      },
      {
        id: 'obs-6',
        question: 'When an evaluation report shows gate FAIL, what does it mean?',
        options: [
          'The UI crashed',
          'At least one metric is below its minimum threshold, so the version should not be published',
          'The dataset was deleted',
          'The user has no permissions',
        ],
        answer: 1,
        explanation: 'The release gate requires every metric to meet its threshold. A single failing metric blocks publication.',
      },
      {
        id: 'obs-7',
        question: 'Why does the Observability page show p95 latency as well as the average?',
        options: [
          'p95 is always smaller than the average',
          'Tail latency shows what the slowest five percent of users experience, which averages hide',
          'p95 is the price of the model',
          'p95 is the number of retries',
        ],
        answer: 1,
        explanation: 'Averages can look healthy while a tail of requests is slow. p95 surfaces that tail.',
      },
    ],
  },
  {
    id: 'azure-compose',
    title: 'Azure deployment and Docker Compose',
    questions: [
      {
        id: 'az-1',
        question: 'What does "docker compose up" do in this project?',
        options: [
          'Deploys to Azure production',
          'Starts PostgreSQL with pgvector, Redis, OPA, the API and the UI together with their networking',
          'Deletes all volumes',
          'Compiles Rego policies into a binary',
        ],
        answer: 1,
        explanation: 'Compose brings the whole local stack up with service names that match the production topology.',
      },
      {
        id: 'az-2',
        question: 'Which Azure service runs the API and UI containers in production?',
        options: ['Azure Container Apps', 'Azure Blob Storage', 'Azure DNS', 'Azure Monitor alerts only'],
        answer: 0,
        explanation: 'Azure Container Apps runs the containers with scaling rules, and images come from Azure Container Registry.',
      },
      {
        id: 'az-3',
        question: 'Which managed service hosts PostgreSQL with the pgvector extension in Azure?',
        options: [
          'Azure Database for PostgreSQL Flexible Server',
          'Azure Cosmos DB for MongoDB',
          'Azure Files',
          'Azure Queue Storage',
        ],
        answer: 0,
        explanation: 'Azure Database for PostgreSQL Flexible Server supports pgvector, which keeps vector search in the same managed database.',
      },
      {
        id: 'az-4',
        question: 'Where do Azure OpenAI keys and database passwords belong?',
        options: [
          'In the container image',
          'In Azure Key Vault, injected into the backend at runtime',
          'In the browser localStorage',
          'In a public GitHub repository',
        ],
        answer: 1,
        explanation: 'Key Vault stores secrets with access audit. The image and the browser never contain them.',
      },
      {
        id: 'az-5',
        question: 'What is the Vite proxy for in the frontend container?',
        options: [
          'It caches model answers',
          'It forwards /v1, /health, /openapi.json and /docs to the API so the browser uses one origin',
          'It encrypts the database',
          'It replaces OPA',
        ],
        answer: 1,
        explanation: 'The proxy keeps the browser on one origin, avoiding CORS configuration and keeping the API target private.',
      },
      {
        id: 'az-6',
        question: 'Why is SSE (server-sent events) proxied with a long proxy timeout and without buffering?',
        options: [
          'Because SSE needs gzip compression',
          'Because the run timeline needs frames as they happen, and a short timeout would cut a long run',
          'Because SSE uses UDP',
          'Because SSE is only used for login',
        ],
        answer: 1,
        explanation: 'Buffering or short timeouts would delay or cut the event stream, so the timeline would not update live.',
      },
      {
        id: 'az-7',
        question: 'Which health endpoint reports whether postgres, redis, opa and the LLM provider are reachable?',
        options: ['/health/live', '/health/ready', '/openapi.json', '/docs'],
        answer: 1,
        explanation: '/health/ready checks dependencies, while /health/live only confirms the process is running.',
      },
    ],
  },
];

export const TOTAL_QUIZ_QUESTIONS = QUIZ_SETS.reduce((n, s) => n + s.questions.length, 0);
