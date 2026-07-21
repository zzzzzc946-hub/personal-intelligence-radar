import { readdirSync, readFileSync, statSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

import { API_BASE_PATH } from "./client";

const expectedPaths = [
  "/api/v1/health",
  "/api/v1/intelligence/radar",
  "/api/v1/intelligence/{entity_kind}/{entity_id}",
  "/api/v1/intelligence/{entity_kind}/{entity_id}/evidence",
  "/api/v1/intelligence/{entity_kind}/{entity_id}/conflicts",
  "/api/v1/intelligence/{entity_kind}/{entity_id}/feedback",
  "/api/v1/governance/providers/health",
  "/api/v1/governance/capabilities",
  "/api/v1/governance/workspaces/{workspace_id}/budget",
  "/api/v1/governance/tool-calls",
  "/api/v1/knowledge/sources/{source_id}/sync",
  "/api/v1/knowledge/sources/{source_id}/status",
  "/api/v1/knowledge/profile/drafts",
  "/api/v1/knowledge/profile/drafts/{draft_id}/confirm",
  "/api/v1/operations/jobs",
  "/api/v1/operations/health",
  "/api/v1/operations/backup",
  "/api/v1/platforms/sources",
  "/api/v1/platforms/sources/{source_id}/observations",
  "/api/v1/platforms/sources/{source_id}/fetch",
  "/api/v1/platforms/tikhub/health",
  "/api/v1/setup/bootstrap",
  "/api/v1/setup/catalog",
  "/api/v1/setup/state",
  "/api/v1/trends/free-feeds/fetch",
  "/api/v1/trends/free-feeds/jobs/{job_id}",
  "/api/v1/trends/sources/{source_id}/fetch",
  "/api/v1/trends/sources/{source_id}/health",
  "/api/v1/trends/sources/{source_id}/history",
].sort();

const intelligenceOperations = {
  "GET /api/v1/intelligence/radar": "get_today_radar",
  "GET /api/v1/intelligence/{entity_kind}/{entity_id}": "get_intelligence_entity",
  "GET /api/v1/intelligence/{entity_kind}/{entity_id}/evidence": "list_intelligence_evidence",
  "GET /api/v1/intelligence/{entity_kind}/{entity_id}/conflicts": "list_intelligence_conflicts",
  "POST /api/v1/intelligence/{entity_kind}/{entity_id}/feedback": "create_intelligence_feedback",
};

function sourceFiles(directory: string): string[] {
  return readdirSync(directory).flatMap((name) => {
    const path = resolve(directory, name);
    if (path.endsWith("schema.d.ts")) return [];
    return statSync(path).isDirectory() ? sourceFiles(path) : /\.[jt]sx?$/.test(path) ? [path] : [];
  });
}

describe("generated API contract", () => {
  it("contains all merged API paths and stable intelligence operations", () => {
    const schema = JSON.parse(
      readFileSync(resolve(process.cwd(), "openapi.json"), "utf8"),
    ) as {
      paths: Record<string, Record<string, { operationId?: string }>>;
    };

    expect(Object.keys(schema.paths).sort()).toEqual(expectedPaths);
    for (const [key, operationId] of Object.entries(intelligenceOperations)) {
      const [method, path] = key.split(" ", 2);
      expect(schema.paths[path][method.toLowerCase()].operationId).toBe(operationId);
    }
  });

  it("uses the loopback-relative API base path", () => {
    expect(API_BASE_PATH).toBe("/api/v1");
    expect(API_BASE_PATH).not.toMatch(/^https?:/);
  });

  it("does not declare handwritten backend response interfaces", () => {
    for (const file of sourceFiles(resolve(process.cwd(), "src"))) {
      const source = readFileSync(file, "utf8");
      expect(source, file).not.toMatch(/interface\s+\w*(Response|Request|Dto)\w*\b/i);
    }
  });
});
