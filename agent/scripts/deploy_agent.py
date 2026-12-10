"""Create or update the site-rag Foundry agent from agent.json + instructions.md.

Uses the current Foundry agent model (prompt agents with versions) through azure-ai-projects.
A SHA-256 of the resolved definition is stored in each version's metadata; a new version is
created only when it differs from the latest version's hash. Auth: your `az login` (Entra ID).
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from azure.ai.projects import AIProjectClient
from azure.core.exceptions import ResourceNotFoundError
from azure.identity import AzureCliCredential


def load_definition(agent_file: Path, connection_id: str) -> tuple[dict, dict]:
    spec = json.loads(agent_file.read_text(encoding="utf-8"))
    definition = spec["definition"]

    # "@file" pulls the instructions from a file next to agent.json.
    instructions = definition.get("instructions", "")
    if instructions.startswith("@"):
        definition["instructions"] = (agent_file.parent / instructions[1:]).read_text(encoding="utf-8").strip()

    text = json.dumps(definition).replace("${SEARCH_CONNECTION_ID}", connection_id)
    if "${" in text:
        sys.exit(f"{agent_file} still contains a ${{...}} placeholder after substitution.")
    return spec, json.loads(text)


def definition_hash(definition: dict) -> str:
    canonical = json.dumps(definition, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def latest_version(project: AIProjectClient, name: str):
    try:
        return next(iter(project.agents.list_versions(name, limit=1, order="desc")), None)
    except ResourceNotFoundError:
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-endpoint", required=True)
    parser.add_argument("--agent-file", required=True, type=Path)
    args = parser.parse_args()

    spec = json.loads(args.agent_file.read_text(encoding="utf-8"))
    name = spec["name"]

    with AIProjectClient(endpoint=args.project_endpoint, credential=AzureCliCredential()) as project:
        connection_id = project.connections.get(spec["search_connection_name"]).id
        _, definition = load_definition(args.agent_file, connection_id)
        digest = definition_hash(definition)

        current = latest_version(project, name)
        if current is not None and (current.metadata or {}).get("definition_sha256") == digest:
            version = current
            print(f"Agent {name} is up to date (version {version.version}); no new version created.")
        else:
            version = project.agents.create_version(
                name,
                body={
                    "definition": definition,
                    "description": spec.get("description", ""),
                    "metadata": {"definition_sha256": digest, "source": "site-rag-lab/agent"},
                },
            )
            print(f"Created agent {name} version {version.version}.")

    print()
    print(f"Agent:      {name}")
    print(f"Version:    {version.version}")
    print(f"Model:      {definition['model']}")
    print(f"Search:     {definition['tools'][0]['azure_ai_search']['indexes'][0]['index_name']} "
          f"via connection {spec['search_connection_name']}")
    print()
    print("Try it in the Foundry playground: open https://ai.azure.com, select the project, then")
    print(f"Agents > {name} > Playground. The search service must be up (search/scripts/up.ps1).")


if __name__ == "__main__":
    main()
