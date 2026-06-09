/**
 * API client — thin wrappers around the FastAPI backend.
 * All calls go to /api/v1/knowledge (proxied to localhost:8000 in dev).
 */

const BASE = "/api/v1/knowledge";

export interface KnowledgeUnit {
  id: string;
  type: "CONVENTION" | "DECISION" | "PROCESS" | "POLICY";
  title: string;
  body: string;
  confidence: number;
  source_type: string;
  source_url: string;
  author: string;
  entities: string[];
  department: string;
  status: "DRAFT" | "PUBLISHED" | "REJECTED";
  created_at: string;
  updated_at: string;
}

/** Fetch units, optionally filtered by status and/or department */
export async function listUnits(
  status?: string,
  department?: string
): Promise<KnowledgeUnit[]> {
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  if (department) params.set("department", department);
  const res = await fetch(`${BASE}/?${params}`);
  if (!res.ok) throw new Error("Failed to fetch units");
  return res.json();
}

/** Approve a DRAFT — sets status to PUBLISHED */
export async function approveUnit(id: string): Promise<KnowledgeUnit> {
  const res = await fetch(`${BASE}/${id}/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
  if (!res.ok) throw new Error("Failed to approve unit");
  return res.json();
}

/** Reject a DRAFT — marks it as noise */
export async function rejectUnit(id: string): Promise<KnowledgeUnit> {
  const res = await fetch(`${BASE}/${id}/reject`, {
    method: "POST",
  });
  if (!res.ok) throw new Error("Failed to reject unit");
  return res.json();
}
