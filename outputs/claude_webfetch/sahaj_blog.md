I can't reproduce the full page verbatim, but here is a concise summary.

**"Reverse Engineering a 10,000-File Codebase With Agents"** (Sahaj, by Harshad Pradip Nawathe and Karun Japhet) describes how the authors mapped a legacy enterprise monolith (frontend, backend, migrations, and infrastructure in one repository, originally written on Spring 2) so the client could plan a decomposition.

- **Why one big prompt fails:** On large codebases, agents exhaust their context, lose earlier details, and fill gaps with confident inventions. A larger context window only delays the problem.
- **The APS pattern:** Acknowledge the context limit, partition the work into small isolated pieces, then synthesise the partial results.
- **Mechanical vs. cognitive work:** Parsing and indexing go to deterministic tools. The LLM handles interpretation, such as drawing boundaries and naming domains.
- **Pipeline layers:**
  - *Scout* reads build files to produce the module skeleton.
  - *Cartographer* builds a symbol index per module.
  - *Specialists* (Archaeologist, Taxonomist, Beanstalk Jack) read code selectively for domain models, layers, and Spring wiring.
  - *Surveyors* (Surveyor, Port Mapper, Choreographer) propose service boundaries, integration points, and workflows.
  - *Chronicler* writes documentation from earlier layers' outputs, without reading code.
  - *Conductor* orchestrates subagents in a hub-and-spoke design.
- **Outputs:** A symbol index over 10,000+ files, about 200 documents, 400+ mapped database tables, API catalogues, 15+ candidate service boundaries, 80+ workflows, and C4 diagrams.
- **Lessons:**
  - Validate each layer with developers before moving on. This surfaced workflows missed because Apache Camel routes weren't indexed.
  - Treat layer outputs as contracts. Swapping the slow LSP-based indexer for tree-sitter cut index build time to about 10 seconds without changing downstream layers.
  - Cost matters. A full run cost roughly $100–125, while a partial run costs under $5. In a root-cause-analysis test on 12 known defects, plain Claude Code used fewer tool calls and tokens than the knowledge-base approach, because the knowledge base lacked a tool for tracing full call chains.
- **Next steps:** Pin cheaper models to deterministic tasks and run the pipeline in CI with `claude -p`.