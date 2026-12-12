const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
const REQUEST_TIMEOUT_MS = 5_000;

export interface Project {
  id: string;
  name: string;
  description: string | null;
  status: "ACTIVE" | "ARCHIVED";
  created_at: string;
  updated_at: string;
}

export type JobStatus = "PENDING" | "RUNNING" | "COMPLETED" | "FAILED" | "CANCELLED";

export interface ProcessingJob {
  id: string;
  project_id: string;
  source_id: string | null;
  status: JobStatus;
  current_stage: string | null;
  progress: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface Dashboard {
  project_count: number;
  generated_clip_count: number;
  active_job_count: number;
  processing_available: boolean;
  recent_projects: Project[];
  recent_jobs: ProcessingJob[];
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status?: number
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS)
    });
  } catch (error) {
    const message = error instanceof DOMException && error.name === "TimeoutError"
      ? "The local API did not respond in time."
      : "Cannot reach the local API. Check that the backend is running.";
    throw new ApiError(message);
  }

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    const detail = typeof body?.detail === "string" ? body.detail : `Request failed (${response.status}).`;
    throw new ApiError(detail, response.status);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const api = {
  dashboard: () => request<Dashboard>("/dashboard"),
  health: () => request<{ status: string; service: string }>("/health"),
  listProjects: () => request<Project[]>("/projects"),
  getProject: (id: string) => request<Project>(`/projects/${id}`),
  createProject: (name: string, description: string) =>
    request<Project>("/projects", { method: "POST", body: JSON.stringify({ name, description: description || null }) }),
  updateProject: (id: string, values: Pick<Project, "name" | "description" | "status">) =>
    request<Project>(`/projects/${id}`, { method: "PATCH", body: JSON.stringify(values) }),
  deleteProject: (id: string) => request<void>(`/projects/${id}`, { method: "DELETE" }),
  createJob: (projectId: string) =>
    request<ProcessingJob>("/jobs", { method: "POST", body: JSON.stringify({ project_id: projectId }) }),
  listJobs: () => request<ProcessingJob[]>("/jobs"),
  cancelJob: (id: string) => request<ProcessingJob>(`/jobs/${id}/cancel`, { method: "POST" })
};
