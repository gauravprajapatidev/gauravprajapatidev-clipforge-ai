const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
const REQUEST_TIMEOUT_MS = 5_000;

export interface Project {
  id: string;
  name: string;
  description: string | null;
  status: "ACTIVE" | "ARCHIVED";
  created_at: string;
  updated_at: string;
}

export type JobStatus =
  "PENDING" | "RUNNING" | "COMPLETED" | "FAILED" | "CANCELLED";
export type SourceStatus =
  "UPLOADING" | "ACQUIRING" | "READY" | "FAILED" | "CANCELLED";

export interface SourceVideo {
  id: string;
  project_id: string;
  source_type: "UPLOAD" | "URL";
  status: SourceStatus;
  original_filename: string | null;
  source_url: string | null;
  title: string | null;
  duration_seconds: number | null;
  file_size: number;
  bytes_received: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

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

export interface ClipCandidate {
  id: string;
  job_id: string;
  source_id: string;
  start_seconds: number;
  end_seconds: number;
  original_start_seconds: number | null;
  original_end_seconds: number | null;
  duration_seconds: number;
  transcript: string;
  discovery_source: string;
  score: number;
  score_signals: Record<string, number>;
  score_explanations: Record<string, string>;
  score_version: string;
  diagnostics: string[];
  review_status: "PENDING" | "KEEP" | "DISCARD";
  created_at: string;
}

export interface ClipRender {
  id: string;
  candidate_id: string | null;
  source_id: string;
  start_seconds: number;
  end_seconds: number;
  status: "PENDING" | "RUNNING" | "COMPLETED" | "FAILED" | "CANCELLED";
  preferences: { width: number; height: number; aspect_ratio: string };
  file_size_bytes: number | null;
  duration_seconds: number | null;
  error_message: string | null;
  progress: number;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  download_url: string | null;
}

export interface ClipLibraryItem {
  id: string;
  project_id: string;
  project_name: string;
  origin: "MANUAL" | "AI_CANDIDATE";
  candidate_id: string | null;
  transcript: string;
  start_seconds: number;
  end_seconds: number;
  duration_seconds: number;
  width: number;
  height: number;
  completed_at: string;
  file_size_bytes: number;
  download_url: string;
}

export interface ClipLibraryPage {
  items: ClipLibraryItem[];
  total_count: number;
  limit: number;
  offset: number;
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
    readonly status?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function downloadClipArchive(renderIds: string[]): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/renders/archive`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ render_ids: renderIds }),
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
  } catch {
    throw new ApiError(
      "Cannot reach the local API. Check that the backend is running.",
    );
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as {
      detail?: unknown;
    } | null;
    throw new ApiError(
      typeof body?.detail === "string"
        ? body.detail
        : `Request failed (${response.status}).`,
      response.status,
    );
  }
  const objectUrl = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = "clipforge-clips.zip";
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1_000);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
  } catch (error) {
    const message =
      error instanceof DOMException && error.name === "TimeoutError"
        ? "The local API did not respond in time."
        : "Cannot reach the local API. Check that the backend is running.";
    throw new ApiError(message);
  }

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as {
      detail?: unknown;
    } | null;
    const detail =
      typeof body?.detail === "string"
        ? body.detail
        : `Request failed (${response.status}).`;
    throw new ApiError(detail, response.status);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const api = {
  dashboard: () => request<Dashboard>("/dashboard"),
  health: () => request<{ status: string; service: string }>("/health"),
  workerHealth: () => request<{ available: boolean; status: string; last_heartbeat: string | null }>("/worker/health"),
  listProjects: () => request<Project[]>("/projects"),
  getProject: (id: string) => request<Project>(`/projects/${id}`),
  createProject: (name: string, description: string) =>
    request<Project>("/projects", {
      method: "POST",
      body: JSON.stringify({ name, description: description || null }),
    }),
  updateProject: (
    id: string,
    values: Pick<Project, "name" | "description" | "status">,
  ) =>
    request<Project>(`/projects/${id}`, {
      method: "PATCH",
      body: JSON.stringify(values),
    }),
  deleteProject: (id: string) =>
    request<void>(`/projects/${id}`, { method: "DELETE" }),
  createJob: (projectId: string, sourceId: string) =>
    request<ProcessingJob>("/jobs", {
      method: "POST",
      body: JSON.stringify({ project_id: projectId, source_id: sourceId }),
    }),
  listClipCandidates: (jobId: string) =>
    request<ClipCandidate[]>(`/jobs/${jobId}/clips`),
  reviewClipCandidate: (id: string, review_status: "KEEP" | "DISCARD") =>
    request<ClipCandidate>(`/clips/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ review_status }),
    }),
  createClipRender: (
    id: string,
    width: number,
    height: number,
    aspect_ratio: string,
  ) =>
    request<ClipRender>(`/clips/${id}/renders`, {
      method: "POST",
      body: JSON.stringify({ width, height, aspect_ratio }),
    }),
  listClipRenders: (id: string) =>
    request<ClipRender[]>(`/clips/${id}/renders`),
  createManualClipRender: (
    sourceId: string,
    start_seconds: number,
    end_seconds: number,
    width: number,
    height: number,
    aspect_ratio: string,
  ) =>
    request<ClipRender>(`/sources/${sourceId}/renders`, {
      method: "POST",
      body: JSON.stringify({
        start_seconds,
        end_seconds,
        width,
        height,
        aspect_ratio,
      }),
    }),
  getClipRender: (id: string) => request<ClipRender>(`/renders/${id}`),
  listClipLibrary: (projectId?: string, limit = 50, offset = 0) =>
    request<ClipLibraryPage>(
      `/renders/library?limit=${limit}&offset=${offset}${projectId ? `&project_id=${encodeURIComponent(projectId)}` : ""}`,
    ),
  cancelClipRender: (id: string) =>
    request<ClipRender>(`/renders/${id}/cancel`, { method: "POST" }),
  retryClipRender: (id: string) =>
    request<ClipRender>(`/renders/${id}/retry`, { method: "POST" }),
  downloadClipArchive,
  renderDownloadUrl: (path: string) => `${API_BASE_URL}${path}`,
  sourceVideoUrl: (id: string) => `${API_BASE_URL}/api/v1/sources/${id}/video`,
  listSources: (projectId: string) =>
    request<SourceVideo[]>(`/sources?project_id=${projectId}`),
  initializeUpload: (projectId: string, file: File) =>
    request<SourceVideo>("/sources/uploads", {
      method: "POST",
      body: JSON.stringify({
        project_id: projectId,
        filename: file.name,
        file_size: file.size,
      }),
    }),
  uploadSource: (
    sourceId: string,
    file: File,
    onProgress: (percentage: number) => void,
  ) => {
    const xhr = new XMLHttpRequest();
    const promise = new Promise<SourceVideo>((resolve, reject) => {
      xhr.open("PUT", `${API_BASE_URL}/api/v1/sources/${sourceId}/content`);
      xhr.setRequestHeader(
        "Content-Type",
        file.type || "application/octet-stream",
      );
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable)
          onProgress(Math.round((event.loaded / event.total) * 100));
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300)
          resolve(xhr.response as SourceVideo);
        else {
          const detail = (xhr.response as { detail?: unknown } | null)?.detail;
          reject(
            new ApiError(
              typeof detail === "string"
                ? detail
                : `Upload failed (${xhr.status}).`,
              xhr.status,
            ),
          );
        }
      };
      xhr.onerror = () =>
        reject(
          new ApiError(
            "Upload failed. Check the API connection and try again.",
          ),
        );
      xhr.onabort = () => reject(new ApiError("Upload cancelled."));
      xhr.responseType = "json";
      xhr.send(file);
    });
    return { xhr, promise };
  },
  createUrlSource: (projectId: string, url: string) =>
    request<SourceVideo>("/sources/url", {
      method: "POST",
      body: JSON.stringify({ project_id: projectId, url }),
    }),
  cancelSource: (sourceId: string) =>
    request<SourceVideo>(`/sources/${sourceId}/cancel`, { method: "POST" }),
  listJobs: () => request<ProcessingJob[]>("/jobs"),
  cancelJob: (id: string) =>
    request<ProcessingJob>(`/jobs/${id}/cancel`, { method: "POST" }),
};
