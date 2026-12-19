"use client";

import {
  Activity,
  Check,
  Clapperboard,
  Download,
  FolderKanban,
  LoaderCircle,
  Plus,
  RefreshCw,
  Trash2,
  Upload,
  Video,
  X,
} from "lucide-react";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";

import {
  ApiError,
  api,
  ClipCandidate,
  ClipLibraryPage,
  ClipRender,
  Dashboard,
  ProcessingJob,
  Project,
  SourceVideo,
} from "@/lib/api";

function formatDate(value: string) {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function formatTimestamp(seconds: number) {
  const total = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const remainder = total % 60;
  return hours > 0
    ? `${hours}:${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`
    : `${minutes}:${String(remainder).padStart(2, "0")}`;
}

function formatFileSize(bytes: number) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function gcd(left: number, right: number): number {
  return right === 0 ? left : gcd(right, left % right);
}

function messageFor(error: unknown) {
  return error instanceof ApiError
    ? error.message
    : "Something went wrong. Try again.";
}

async function loadWorkspace(projectId?: string, libraryOffset = 0) {
  const [dashboard, projects, jobs, clipLibrary] = await Promise.all([
    api.dashboard(),
    api.listProjects(),
    api.listJobs(),
    api.listClipLibrary(projectId, 50, libraryOffset),
  ]);
  return { dashboard, projects, jobs, clipLibrary };
}

const statusColors: Record<ProcessingJob["status"], string> = {
  PENDING: "text-amber-300",
  RUNNING: "text-sky-300",
  COMPLETED: "text-emerald-300",
  FAILED: "text-rose-300",
  CANCELLED: "text-slate-400",
};

export default function Home() {
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [jobs, setJobs] = useState<ProcessingJob[]>([]);
  const [clipLibrary, setClipLibrary] = useState<ClipLibraryPage | null>(null);
  const [libraryProjectId, setLibraryProjectId] = useState("");
  const [libraryOffset, setLibraryOffset] = useState(0);
  const [selectedLibraryIds, setSelectedLibraryIds] = useState<string[]>([]);
  const [archiveBusy, setArchiveBusy] = useState(false);
  const [candidatesByJob, setCandidatesByJob] = useState<
    Record<string, ClipCandidate[]>
  >({});
  const [rendersByCandidate, setRendersByCandidate] = useState<
    Record<string, ClipRender[]>
  >({});
  const [renderSize, setRenderSize] = useState("1080x1920");
  const [manualSourceId, setManualSourceId] = useState<string | null>(null);
  const [manualStart, setManualStart] = useState("0");
  const [manualEnd, setManualEnd] = useState("30");
  const [manualRender, setManualRender] = useState<ClipRender | null>(null);
  const [manualRenderBusy, setManualRenderBusy] = useState(false);
  const [candidateFilter, setCandidateFilter] = useState<
    "ALL" | ClipCandidate["review_status"]
  >("ALL");
  const [candidateSort, setCandidateSort] = useState<
    "score" | "start_seconds" | "duration_seconds"
  >("score");
  const [sources, setSources] = useState<SourceVideo[]>([]);
  const [sourceProjectId, setSourceProjectId] = useState<string | null>(null);
  const [uploadingSourceId, setUploadingSourceId] = useState<string | null>(
    null,
  );
  const [uploadProgress, setUploadProgress] = useState(0);
  const [urlBusy, setUrlBusy] = useState(false);
  const uploadRequest = useRef<XMLHttpRequest | null>(null);
  const manualVideoRef = useRef<HTMLVideoElement | null>(null);
  const activeUpload = useRef<string | null>(null);
  const uploadCancelled = useRef(false);
  const [selected, setSelected] = useState<Project | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [showCreate, setShowCreate] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const selectedProjectId = selected?.id;
  const currentSources = sourceProjectId === selectedProjectId ? sources : [];

  async function exportSelectedClips() {
    if (selectedLibraryIds.length === 0) return;
    setArchiveBusy(true);
    setError("");
    try {
      await api.downloadClipArchive(selectedLibraryIds);
      setNotice(
        `Archive download started for ${selectedLibraryIds.length} clips.`,
      );
    } catch (cause) {
      setError(messageFor(cause));
    } finally {
      setArchiveBusy(false);
    }
  }

  useEffect(() => {
    const completed = jobs.filter((job) => job.status === "COMPLETED");
    let active = true;
    Promise.all(
      completed.map(
        async (job) => [job.id, await api.listClipCandidates(job.id)] as const,
      ),
    )
      .then((entries) => {
        if (active) setCandidatesByJob(Object.fromEntries(entries));
      })
      .catch((cause: unknown) => {
        if (active) setError(messageFor(cause));
      });
    return () => {
      active = false;
    };
  }, [jobs]);

  useEffect(() => {
    const candidates = Object.values(candidatesByJob).flat();
    if (!candidates.length) return;
    let active = true;
    Promise.all(
      candidates.map(
        async (candidate) =>
          [candidate.id, await api.listClipRenders(candidate.id)] as const,
      ),
    )
      .then((entries) => {
        if (active) setRendersByCandidate(Object.fromEntries(entries));
      })
      .catch((cause: unknown) => {
        if (active) setError(messageFor(cause));
      });
    return () => {
      active = false;
    };
  }, [candidatesByJob]);

  useEffect(() => {
    const pending = Object.values(rendersByCandidate)
      .flat()
      .some(
        (render) => render.status === "PENDING" || render.status === "RUNNING",
      );
    if (!pending) return;
    const timer = window.setInterval(() => {
      const candidateIds = Object.keys(rendersByCandidate);
      Promise.all([
        Promise.all(
          candidateIds.map(
            async (id) => [id, await api.listClipRenders(id)] as const,
          ),
        ),
        api.listClipLibrary(libraryProjectId || undefined, 50, libraryOffset),
      ])
        .then(([entries, library]) => {
          setRendersByCandidate(Object.fromEntries(entries));
          setClipLibrary(library);
        })
        .catch((cause: unknown) => setError(messageFor(cause)));
    }, 2000);
    return () => window.clearInterval(timer);
  }, [libraryOffset, libraryProjectId, rendersByCandidate]);

  useEffect(() => {
    if (!manualRender || !["PENDING", "RUNNING"].includes(manualRender.status))
      return;
    const timer = window.setInterval(() => {
      void api
        .getClipRender(manualRender.id)
        .then((updated) => {
          setManualRender(updated);
          if (updated.status === "COMPLETED") {
            setNotice("Manual clip rendered successfully.");
            void api
              .listClipLibrary(libraryProjectId || undefined, 50, libraryOffset)
              .then(setClipLibrary)
              .catch((cause: unknown) => setError(messageFor(cause)));
          }
        })
        .catch((cause: unknown) => setError(messageFor(cause)));
    }, 1500);
    return () => window.clearInterval(timer);
  }, [manualRender, libraryOffset, libraryProjectId]);

  const refresh = useCallback(async () => {
    try {
      const snapshot = await loadWorkspace(
        libraryProjectId || undefined,
        libraryOffset,
      );
      setDashboard(snapshot.dashboard);
      setProjects(snapshot.projects);
      setJobs(snapshot.jobs);
      setClipLibrary(snapshot.clipLibrary);
      setError("");
    } catch (cause) {
      setError(messageFor(cause));
    } finally {
      setLoading(false);
    }
  }, [libraryOffset, libraryProjectId]);

  useEffect(() => {
    if (
      !jobs.some((job) => job.status === "PENDING" || job.status === "RUNNING")
    )
      return;
    const timer = window.setInterval(() => {
      void refresh();
    }, 2000);
    return () => window.clearInterval(timer);
  }, [jobs, refresh]);

  useEffect(() => {
    let active = true;
    loadWorkspace(libraryProjectId || undefined, libraryOffset)
      .then((snapshot) => {
        if (!active) return;
        setDashboard(snapshot.dashboard);
        setProjects(snapshot.projects);
        setJobs(snapshot.jobs);
        setClipLibrary(snapshot.clipLibrary);
        setError("");
      })
      .catch((cause: unknown) => {
        if (active) setError(messageFor(cause));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [libraryOffset, libraryProjectId]);

  useEffect(() => {
    if (loading) return;
    let active = true;
    api
      .listClipLibrary(libraryProjectId || undefined, 50, libraryOffset)
      .then((page) => {
        if (active) setClipLibrary(page);
      })
      .catch((cause: unknown) => {
        if (active) setError(messageFor(cause));
      });
    return () => {
      active = false;
    };
  }, [libraryOffset, libraryProjectId, loading]);

  useEffect(() => {
    const projectId = selectedProjectId;
    if (!projectId) return;
    let active = true;
    const loadSources = () =>
      api
        .listSources(projectId)
        .then((items) => {
          if (active) {
            setSources(items);
            setSourceProjectId(projectId);
          }
        })
        .catch((cause: unknown) => {
          if (active) setError(messageFor(cause));
        });
    void loadSources();
    const timer = window.setInterval(() => {
      void loadSources();
    }, 1500);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [selectedProjectId]);

  async function selectProject(project: Project) {
    setSelected(project);
    setSources([]);
    setSourceProjectId(project.id);
    setError("");
    try {
      setSelected(await api.getProject(project.id));
    } catch (cause) {
      setError(messageFor(cause));
    }
  }

  async function createProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const name = String(data.get("name") ?? "").trim();
    const description = String(data.get("description") ?? "").trim();
    if (!name) {
      setError("Enter a project name.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const project = await api.createProject(name, description);
      form.reset();
      setShowCreate(false);
      setNotice("Project created.");
      setSources([]);
      setSourceProjectId(project.id);
      await refresh();
      setSelected(project);
    } catch (cause) {
      setError(messageFor(cause));
    } finally {
      setSaving(false);
    }
  }

  async function updateProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    const data = new FormData(event.currentTarget);
    setSaving(true);
    setError("");
    try {
      const updated = await api.updateProject(selected.id, {
        name: String(data.get("name") ?? "").trim(),
        description: String(data.get("description") ?? "").trim() || null,
        status: data.get("status") === "ARCHIVED" ? "ARCHIVED" : "ACTIVE",
      });
      setSelected(updated);
      setNotice("Project details saved.");
      await refresh();
    } catch (cause) {
      setError(messageFor(cause));
    } finally {
      setSaving(false);
    }
  }

  async function deleteProject() {
    if (!selected) return;
    const confirmed = window.confirm(
      `Delete “${selected.name}”? Its project and job history will be removed.`,
    );
    if (!confirmed) return;
    setSaving(true);
    setError("");
    try {
      await api.deleteProject(selected.id);
      setSelected(null);
      setSources([]);
      setSourceProjectId(null);
      setNotice("Project deleted.");
      await refresh();
    } catch (cause) {
      setError(messageFor(cause));
    } finally {
      setSaving(false);
    }
  }

  async function startJob(source: SourceVideo) {
    if (!selected || source.status !== "READY") return;
    setSaving(true);
    setError("");
    try {
      const job = await api.createJob(selected.id, source.id);
      setNotice(
        "Clip discovery queued. The local worker will analyze and rank candidates.",
      );
      setJobs((current) => [job, ...current]);
      await refresh();
    } catch (cause) {
      setError(messageFor(cause));
    } finally {
      setSaving(false);
    }
  }

  async function uploadVideo(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    const form = event.currentTarget;
    const fileInput = form.elements.namedItem(
      "video",
    ) as HTMLInputElement | null;
    const file = fileInput?.files?.[0];
    if (!file) return;
    setError("");
    setUploadProgress(0);
    uploadCancelled.current = false;
    try {
      const source = await api.initializeUpload(selected.id, file);
      activeUpload.current = source.id;
      setUploadingSourceId(source.id);
      setSources((current) => [source, ...current]);
      const upload = api.uploadSource(source.id, file, setUploadProgress);
      uploadRequest.current = upload.xhr;
      await upload.promise;
      setNotice("Video uploaded and ready.");
      if (fileInput) fileInput.value = "";
      setSources(await api.listSources(selected.id));
    } catch (cause) {
      if (!uploadCancelled.current) setError(messageFor(cause));
    } finally {
      activeUpload.current = null;
      setUploadingSourceId(null);
      uploadRequest.current = null;
      setUploadProgress(0);
    }
  }

  async function importVideoUrl(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const url = String(data.get("url") ?? "").trim();
    setUrlBusy(true);
    setError("");
    try {
      const source = await api.createUrlSource(selected.id, url);
      setSources((current) => [source, ...current]);
      form.reset();
      setNotice("URL added. Download is running locally.");
    } catch (cause) {
      setError(messageFor(cause));
    } finally {
      setUrlBusy(false);
    }
  }

  async function cancelSource(source: SourceVideo) {
    if (activeUpload.current === source.id) {
      uploadCancelled.current = true;
    }
    try {
      const cancelled = await api.cancelSource(source.id);
      if (activeUpload.current === source.id) uploadRequest.current?.abort();
      setSources((current) =>
        current.map((item) => (item.id === source.id ? cancelled : item)),
      );
      setNotice("Source acquisition cancelled.");
    } catch (cause) {
      setError(messageFor(cause));
    }
  }

  async function cancelJob(job: ProcessingJob) {
    setSaving(true);
    setError("");
    try {
      await api.cancelJob(job.id);
      setNotice("Job cancelled.");
      await refresh();
    } catch (cause) {
      setError(messageFor(cause));
    } finally {
      setSaving(false);
    }
  }

  async function reviewCandidate(
    candidate: ClipCandidate,
    review_status: "KEEP" | "DISCARD",
  ) {
    try {
      const updated = await api.reviewClipCandidate(
        candidate.id,
        review_status,
      );
      setCandidatesByJob((current) => ({
        ...current,
        [candidate.job_id]: (current[candidate.job_id] ?? []).map((item) =>
          item.id === updated.id ? updated : item,
        ),
      }));
      setNotice(`Candidate marked ${review_status.toLowerCase()}.`);
    } catch (cause) {
      setError(messageFor(cause));
    }
  }

  async function renderCandidate(candidate: ClipCandidate) {
    const [width, height] = renderSize.split("x").map(Number);
    try {
      const render = await api.createClipRender(
        candidate.id,
        width,
        height,
        `${width / gcd(width, height)}:${height / gcd(width, height)}`,
      );
      setRendersByCandidate((current) => ({
        ...current,
        [candidate.id]: [...(current[candidate.id] ?? []), render],
      }));
      setNotice("Render queued. It will appear here when ready.");
      setCandidatesByJob((current) => ({
        ...current,
        [candidate.job_id]: (current[candidate.job_id] ?? []).map((item) =>
          item.id === candidate.id ? { ...item, review_status: "KEEP" } : item,
        ),
      }));
    } catch (cause) {
      setError(messageFor(cause));
    }
  }

  async function createManualClip() {
    const source = currentSources.find((item) => item.id === manualSourceId);
    const start = Number(manualStart);
    const end = Number(manualEnd);
    if (!source || !Number.isFinite(start) || !Number.isFinite(end) || end <= start) {
      setError("Enter a valid clip range with an end time after the start time.");
      return;
    }
    if (end - start > 180) {
      setError("Manual clips cannot exceed 180 seconds.");
      return;
    }
    const [width, height] = renderSize.split("x").map(Number);
    setManualRenderBusy(true);
    setError("");
    try {
      const render = await api.createManualClipRender(
        source.id,
        start,
        end,
        width,
        height,
        `${width / gcd(width, height)}:${height / gcd(width, height)}`,
      );
      setManualRender(render);
      setNotice("Manual clip queued for rendering.");
    } catch (cause) {
      setError(messageFor(cause));
    } finally {
      setManualRenderBusy(false);
    }
  }

  async function cancelRender(render: ClipRender) {
    const candidateId = render.candidate_id;
    if (!candidateId) return;
    try {
      const updated = await api.cancelClipRender(render.id);
      setRendersByCandidate((current) => ({
        ...current,
        [candidateId]: (current[candidateId] ?? []).map(
          (item) => (item.id === updated.id ? updated : item),
        ),
      }));
    } catch (cause) {
      setError(messageFor(cause));
    }
  }

  async function retryRender(render: ClipRender) {
    const candidateId = render.candidate_id;
    if (!candidateId) return;
    try {
      const retry = await api.retryClipRender(render.id);
      setRendersByCandidate((current) => ({
        ...current,
        [candidateId]: [...(current[candidateId] ?? []), retry],
      }));
      setNotice("Retry queued. The original render attempt is preserved.");
    } catch (cause) {
      setError(messageFor(cause));
    }
  }

  return (
    <main className="min-h-screen px-4 py-5 sm:px-8 sm:py-8 lg:px-12">
      <div className="mx-auto max-w-7xl">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-white/10 pb-5">
          <a
            className="flex items-center gap-3"
            href="#home"
            aria-label="ClipForge home"
          >
            <span className="brand-mark">
              <Video size={20} strokeWidth={2.2} />
            </span>
            <span>
              <span className="block text-[15px] font-semibold tracking-tight">
                ClipForge
              </span>
              <span className="block text-[11px] tracking-[0.12em] text-slate-500">
                LOCAL VIDEO STUDIO
              </span>
            </span>
          </a>
          <div className="flex items-center gap-3 text-xs text-slate-400">
            <span
              className={`status-dot ${dashboard?.processing_available ? "status-online" : "status-idle"}`}
            />
            {dashboard?.processing_available
              ? "Processor ready"
              : "Project workspace"}
            <button
              className="icon-button"
              onClick={() => void refresh()}
              aria-label="Refresh dashboard"
              disabled={loading}
            >
              <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
            </button>
          </div>
        </header>

        <section className="mb-8 mt-9 flex flex-col justify-between gap-5 md:flex-row md:items-end">
          <div>
            <p className="section-kicker">WORKSPACE / OVERVIEW</p>
            <h1 className="mt-2 text-3xl font-semibold tracking-[-0.04em] sm:text-4xl">
              Your next cut starts here.
            </h1>
            <p className="mt-3 max-w-xl text-sm leading-6 text-slate-400">
              Organize source projects and track processing jobs from one local
              workspace.
            </p>
          </div>
          <button
            className="primary-button"
            onClick={() => setShowCreate((value) => !value)}
          >
            {showCreate ? <X size={16} /> : <Plus size={16} />}
            {showCreate ? "Close form" : "New project"}
          </button>
        </section>

        {error && (
          <div className="feedback feedback-error" role="alert">
            <span>{error}</span>
            <button
              className="ml-auto underline underline-offset-4"
              onClick={() => void refresh()}
            >
              Retry
            </button>
          </div>
        )}
        {notice && !error && (
          <div className="feedback feedback-notice" role="status">
            <Check size={15} /> <span>{notice}</span>
            <button
              aria-label="Dismiss notice"
              className="ml-auto"
              onClick={() => setNotice("")}
            >
              <X size={15} />
            </button>
          </div>
        )}

        <section
          aria-label="Workspace totals"
          className="mb-8 grid grid-cols-2 gap-px overflow-hidden border border-white/10 bg-white/10 sm:grid-cols-4"
        >
          <Metric
            label="Projects"
            value={loading ? "…" : String(dashboard?.project_count ?? "—")}
            icon={<FolderKanban size={16} />}
          />
          <Metric
            label="Generated clips"
            value={
              loading ? "…" : String(dashboard?.generated_clip_count ?? "—")
            }
            icon={<Clapperboard size={16} />}
          />
          <Metric
            label="Active jobs"
            value={loading ? "…" : String(dashboard?.active_job_count ?? "—")}
            icon={<Activity size={16} />}
          />
          <Metric
            label="Processing"
            value={
              loading
                ? "…"
                : dashboard?.processing_available
                  ? "Ready"
                  : "Worker offline"
            }
            icon={<Video size={16} />}
          />
        </section>

        <section aria-labelledby="clip-library-title" className="panel mb-6">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">OUTPUTS</p>
              <h2
                id="clip-library-title"
                className="mt-1 text-lg font-semibold"
              >
                Clip library
                <span className="ml-2 text-sm font-normal text-slate-500">
                  {clipLibrary?.total_count ?? 0}
                </span>
              </h2>
            </div>
            <label className="field-label text-xs">
              Filter by project
              <select
                aria-label="Filter clip library by project"
                className="field-input mt-1 py-1"
                value={libraryProjectId}
                onChange={(event) => {
                  setLibraryProjectId(event.target.value);
                  setLibraryOffset(0);
                  setSelectedLibraryIds([]);
                }}
              >
                <option value="">All projects</option>
                {projects.map((project) => (
                  <option key={project.id} value={project.id}>
                    {project.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="mb-4 flex flex-wrap items-center gap-3 text-xs">
            <button
              className="text-slate-300 underline underline-offset-4 disabled:opacity-40"
              disabled={!clipLibrary?.items.length}
              onClick={() =>
                setSelectedLibraryIds(
                  (clipLibrary?.items ?? []).map((clip) => clip.id),
                )
              }
            >
              Select visible
            </button>
            <button
              className="text-slate-300 underline underline-offset-4 disabled:opacity-40"
              disabled={selectedLibraryIds.length === 0}
              onClick={() => setSelectedLibraryIds([])}
            >
              Clear selection
            </button>
            <button
              className="primary-button ml-auto"
              disabled={selectedLibraryIds.length === 0 || archiveBusy}
              onClick={() => void exportSelectedClips()}
            >
              {archiveBusy ? (
                <LoaderCircle className="animate-spin" size={14} />
              ) : (
                <Download size={14} />
              )}
              Download selected ({selectedLibraryIds.length})
            </button>
          </div>
          {loading || !clipLibrary ? (
            <LoadingRows />
          ) : clipLibrary.items.length === 0 ? (
            <div className="empty-state">
              <Clapperboard size={22} />
              <p>No completed clips yet.</p>
              <span className="text-xs text-slate-500">
                Rendered clips will be collected here.
              </span>
            </div>
          ) : (
            <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {clipLibrary.items.map((clip) => (
                <li
                  key={clip.id}
                  className="min-w-0 border border-white/[0.08] bg-white/[0.02] p-3"
                >
                  <label className="mb-2 flex items-center gap-2 text-xs text-slate-400">
                    <input
                      type="checkbox"
                      checked={selectedLibraryIds.includes(clip.id)}
                      aria-label={`Select ${clip.project_name} clip at ${formatTimestamp(clip.start_seconds)}`}
                      onChange={(event) =>
                        setSelectedLibraryIds((current) =>
                          event.target.checked
                            ? [...current, clip.id]
                            : current.filter((id) => id !== clip.id),
                        )
                      }
                    />
                    Select clip
                  </label>
                  <video
                    aria-label={clip.transcript ? `Preview ${clip.transcript}` : "Preview manual clip"}
                    className="aspect-[9/16] max-h-96 w-full bg-black object-contain"
                    controls
                    preload="metadata"
                    src={api.renderDownloadUrl(clip.download_url)}
                  />
                  <div className="mt-3 flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate text-xs font-medium text-lime-200">
                        {clip.project_name} · {clip.origin === "MANUAL" ? "Manual clip" : "AI candidate"}
                      </p>
                      <p className="mt-1 line-clamp-3 text-sm text-slate-300">
                        {clip.transcript}
                      </p>
                    </div>
                    <a
                      className="shrink-0 text-lime-200 underline underline-offset-4"
                      href={api.renderDownloadUrl(clip.download_url)}
                      download
                    >
                      Download
                    </a>
                  </div>
                  <p className="mt-2 text-xs text-slate-500">
                    {formatTimestamp(clip.start_seconds)}–
                    {formatTimestamp(clip.end_seconds)} · {clip.width}×
                    {clip.height} · {formatFileSize(clip.file_size_bytes)}
                  </p>
                  <time
                    className="mt-1 block text-xs text-slate-600"
                    dateTime={clip.completed_at}
                  >
                    Completed {formatDate(clip.completed_at)}
                  </time>
                </li>
              ))}
            </ul>
          )}
          {clipLibrary && clipLibrary.total_count > clipLibrary.limit && (
            <div className="mt-4 flex items-center justify-end gap-3 text-xs text-slate-400">
              <span>
                {clipLibrary.offset + 1}–
                {Math.min(
                  clipLibrary.offset + clipLibrary.items.length,
                  clipLibrary.total_count,
                )}{" "}
                of {clipLibrary.total_count}
              </span>
              <button
                className="underline underline-offset-4 disabled:opacity-40"
                disabled={clipLibrary.offset === 0}
                onClick={() => {
                  setSelectedLibraryIds([]);
                  setLibraryOffset(
                    Math.max(0, clipLibrary.offset - clipLibrary.limit),
                  );
                }}
              >
                Previous
              </button>
              <button
                className="underline underline-offset-4 disabled:opacity-40"
                disabled={
                  clipLibrary.offset + clipLibrary.items.length >=
                  clipLibrary.total_count
                }
                onClick={() => {
                  setSelectedLibraryIds([]);
                  setLibraryOffset(clipLibrary.offset + clipLibrary.limit);
                }}
              >
                Next
              </button>
            </div>
          )}
        </section>

        {showCreate && (
          <div
            className="modal-backdrop"
            onMouseDown={(event) => {
              if (event.target === event.currentTarget) setShowCreate(false);
            }}
            onKeyDown={(event) => {
              if (event.key === "Escape") setShowCreate(false);
            }}
          >
            <section
              className="panel create-dialog"
              role="dialog"
              aria-modal="true"
              aria-labelledby="create-title"
            >
              <div className="panel-heading">
                <div>
                  <p className="section-kicker">NEW WORKSPACE</p>
                  <h2 id="create-title" className="mt-1 text-lg font-semibold">
                    Create a project
                  </h2>
                </div>
                <button
                  className="icon-button"
                  onClick={() => setShowCreate(false)}
                  aria-label="Close create project form"
                >
                  <X size={16} />
                </button>
              </div>
              <form
                onSubmit={createProject}
                className="grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end"
              >
                <label className="field-label">
                  Project name
                  <input
                    className="field-input"
                    name="name"
                    maxLength={120}
                    required
                    autoFocus
                    placeholder="Interview with Maya"
                  />
                </label>
                <label className="field-label">
                  Description{" "}
                  <span className="font-normal text-slate-500">optional</span>
                  <input
                    className="field-input"
                    name="description"
                    maxLength={1000}
                    placeholder="Episode or source notes"
                  />
                </label>
                <button className="primary-button" disabled={saving}>
                  {saving ? (
                    <LoaderCircle className="animate-spin" size={16} />
                  ) : (
                    <Plus size={16} />
                  )}
                  Create
                </button>
              </form>
            </section>
          </div>
        )}

        <div className="grid gap-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(300px,0.85fr)]">
          <section className="panel min-w-0" aria-labelledby="projects-title">
            <div className="panel-heading">
              <div>
                <p className="section-kicker">LIBRARY</p>
                <h2 id="projects-title" className="mt-1 text-lg font-semibold">
                  Projects{" "}
                  <span className="ml-1 text-sm font-normal text-slate-500">
                    {projects.length}
                  </span>
                </h2>
              </div>
              <FolderKanban className="text-slate-500" size={18} />
            </div>
            {loading ? (
              <LoadingRows />
            ) : projects.length === 0 ? (
              <div className="empty-state">
                <FolderKanban size={22} />
                <p>No projects yet.</p>
                <button
                  className="text-sm text-lime-300 underline underline-offset-4"
                  onClick={() => setShowCreate(true)}
                >
                  Create the first one
                </button>
              </div>
            ) : (
              <ul className="divide-y divide-white/[0.07]">
                {projects.map((project) => (
                  <li key={project.id}>
                    <button
                      className={`project-row ${selected?.id === project.id ? "project-row-selected" : ""}`}
                      onClick={() => void selectProject(project)}
                    >
                      <span className="project-icon">
                        <FolderKanban size={17} />
                      </span>
                      <span className="min-w-0 flex-1 text-left">
                        <span className="block truncate text-sm font-medium text-slate-100">
                          {project.name}
                        </span>
                        <span className="mt-1 block truncate text-xs text-slate-500">
                          {project.description || "No description"}
                        </span>
                      </span>
                      <span
                        className={`state-label ${project.status === "ACTIVE" ? "text-emerald-300" : "text-slate-500"}`}
                      >
                        {project.status.toLowerCase()}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="panel min-w-0" aria-labelledby="detail-title">
            <div className="panel-heading">
              <div>
                <p className="section-kicker">PROJECT DETAILS</p>
                <h2 id="detail-title" className="mt-1 text-lg font-semibold">
                  {selected?.name ?? "Select a project"}
                </h2>
              </div>
              {selected && (
                <span className="state-label text-slate-400">
                  {selected.status.toLowerCase()}
                </span>
              )}
            </div>
            {!selected ? (
              <div className="empty-state">
                <span className="project-icon">
                  <FolderKanban size={18} />
                </span>
                <p>Choose a project to view its details.</p>
              </div>
            ) : (
              <>
                <form className="grid gap-4" onSubmit={updateProject}>
                  <label className="field-label">
                    Name
                    <input
                      key={`${selected.id}-name`}
                      className="field-input"
                      name="name"
                      defaultValue={selected.name}
                      maxLength={120}
                      required
                    />
                  </label>
                  <label className="field-label">
                    Description
                    <textarea
                      key={`${selected.id}-description`}
                      className="field-input min-h-24 resize-y"
                      name="description"
                      defaultValue={selected.description ?? ""}
                      maxLength={1000}
                    />
                  </label>
                  <label className="field-label">
                    Status
                    <select
                      key={`${selected.id}-status`}
                      className="field-input"
                      name="status"
                      defaultValue={selected.status}
                    >
                      <option value="ACTIVE">Active</option>
                      <option value="ARCHIVED">Archived</option>
                    </select>
                  </label>
                  <p className="text-xs text-slate-500">
                    Created {formatDate(selected.created_at)}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <button className="primary-button" disabled={saving}>
                      {saving ? (
                        <LoaderCircle className="animate-spin" size={16} />
                      ) : (
                        <Check size={16} />
                      )}
                      Save details
                    </button>
                    <button
                      className="danger-button ml-auto"
                      disabled={saving}
                      type="button"
                      onClick={() => void deleteProject()}
                      aria-label="Delete selected project"
                    >
                      <Trash2 size={15} />
                      Delete
                    </button>
                  </div>
                </form>
                <p className="mt-4 border-t border-white/10 pt-3 text-xs leading-5 text-slate-500">
                  Choose a ready source below to start local transcription and
                  automatic clip discovery.
                </p>
              </>
            )}
          </section>
        </div>

        <section className="panel mt-6" aria-labelledby="sources-title">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">INGESTION</p>
              <h2 id="sources-title" className="mt-1 text-lg font-semibold">
                Source videos
              </h2>
            </div>
            <Upload className="text-slate-500" size={18} />
          </div>
          {!selected ? (
            <div className="empty-state">
              <Video size={20} />
              <p>Select a project to add source videos.</p>
            </div>
          ) : (
            <>
              <div className="grid gap-6 lg:grid-cols-2">
                <form
                  className="grid content-start gap-3"
                  onSubmit={uploadVideo}
                >
                  <label className="field-label" htmlFor="source-video">
                    Upload a video
                  </label>
                  <input
                    id="source-video"
                    className="field-input"
                    name="video"
                    type="file"
                    accept="video/mp4,video/quicktime,video/x-matroska,video/webm,video/x-msvideo,.mp4,.m4v,.mov,.mkv,.webm,.avi"
                    required
                  />
                  <div className="flex flex-wrap items-center gap-3">
                    <button
                      className="primary-button"
                      disabled={uploadingSourceId !== null}
                    >
                      <Upload size={15} />
                      Upload locally
                    </button>
                    <span className="text-xs text-slate-500">
                      The local API enforces its configured size limit.
                    </span>
                  </div>
                  {uploadingSourceId && (
                    <div className="grid gap-2" aria-live="polite">
                      <div className="flex justify-between text-xs text-slate-400">
                        <span>Uploading video</span>
                        <span>{uploadProgress}%</span>
                      </div>
                      <progress
                        className="upload-progress"
                        max={100}
                        value={uploadProgress}
                        aria-label="Video upload progress"
                      />
                      <button
                        className="w-fit text-xs text-rose-300 underline underline-offset-4"
                        type="button"
                        onClick={() => {
                          const current = currentSources.find(
                            (source) => source.id === uploadingSourceId,
                          );
                          if (current) void cancelSource(current);
                        }}
                      >
                        Cancel upload
                      </button>
                    </div>
                  )}
                </form>
                <form
                  className="grid content-start gap-3"
                  onSubmit={importVideoUrl}
                >
                  <label className="field-label" htmlFor="source-url">
                    Import from a video URL
                  </label>
                  <input
                    id="source-url"
                    className="field-input"
                    name="url"
                    type="url"
                    inputMode="url"
                    placeholder="https://…"
                    required
                  />
                  <div className="flex flex-wrap items-center gap-3">
                    <button className="secondary-button" disabled={urlBusy}>
                      <Download size={15} />
                      {urlBusy ? "Adding URL…" : "Import URL"}
                    </button>
                    <span className="text-xs text-slate-500">
                      Public HTTPS video pages only
                    </span>
                  </div>
                </form>
              </div>
              <div className="mt-6 border-t border-white/10 pt-4">
                <h3 className="mb-2 text-sm font-medium text-slate-200">
                  Project sources{" "}
                  <span className="text-xs font-normal text-slate-500">
                    {sources.length}
                  </span>
                </h3>
                {currentSources.length === 0 ? (
                  <div className="empty-state min-h-28">
                    <p>No source videos yet.</p>
                  </div>
                ) : (
                  <ul className="divide-y divide-white/[0.07]">
                    {currentSources.map((source) => {
                      const active =
                        source.status === "UPLOADING" ||
                        source.status === "ACQUIRING";
                      const label =
                        source.original_filename ??
                        source.title ??
                        source.source_url ??
                        "Video source";
                      const percent =
                        source.file_size > 0
                          ? Math.min(
                              100,
                              Math.round(
                                (source.bytes_received / source.file_size) *
                                  100,
                              ),
                            )
                          : 0;
                      return (
                        <li
                          key={source.id}
                          className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3"
                        >
                          <span
                            className={`state-label ${source.status === "READY" ? "text-emerald-300" : source.status === "FAILED" ? "text-rose-300" : source.status === "CANCELLED" ? "text-slate-500" : "text-sky-300"}`}
                          >
                            {source.status.toLowerCase()}
                          </span>
                          <span
                            className="min-w-0 flex-1 truncate text-sm text-slate-300"
                            title={label}
                          >
                            {label}
                          </span>
                          {active &&
                            source.id !== uploadingSourceId &&
                            source.file_size > 0 && (
                              <span className="text-xs tabular-nums text-slate-400">
                                {percent}%
                              </span>
                            )}
                          {active && (
                            <button
                              className="text-xs text-slate-400 underline underline-offset-4 hover:text-white"
                              onClick={() => void cancelSource(source)}
                            >
                              Cancel
                            </button>
                          )}
                          {source.status === "READY" && (
                            <div className="ml-auto flex flex-wrap items-center gap-2">
                              <button
                                className="secondary-button"
                                disabled={saving}
                                onClick={() => void startJob(source)}
                              >
                                <Clapperboard size={14} />
                                Find clips
                              </button>
                              <button
                                className="secondary-button"
                                onClick={() => {
                                  setManualSourceId((current) => current === source.id ? null : source.id);
                                  setManualStart("0");
                                  setManualEnd(String(Math.min(source.duration_seconds ?? 30, 30)));
                                  setManualRender(null);
                                }}
                              >
                                <Video size={14} />
                                Create clip manually
                              </button>
                            </div>
                          )}
                          {manualSourceId === source.id && source.status === "READY" && (
                            <div className="basis-full rounded border border-white/10 bg-black/20 p-3">
                              <div className="mb-3 flex items-center justify-between gap-3">
                                <div>
                                  <h4 className="text-sm font-semibold text-white">Manual clip editor</h4>
                                  <p className="text-xs text-slate-500">Choose a segment without running AI discovery. Maximum 180 seconds.</p>
                                </div>
                                <button className="text-slate-400 hover:text-white" aria-label="Close manual editor" onClick={() => setManualSourceId(null)}><X size={16} /></button>
                              </div>
                              <video
                                className="mb-3 max-h-[420px] w-full bg-black"
                                controls
                                preload="metadata"
                                ref={manualVideoRef}
                                src={api.sourceVideoUrl(source.id)}
                                onTimeUpdate={(event) => {
                                  const end = Number(manualEnd);
                                  if (Number.isFinite(end) && end > 0 && event.currentTarget.currentTime >= end) {
                                    event.currentTarget.pause();
                                  }
                                }}
                                onLoadedMetadata={(event) => {
                                  const duration = event.currentTarget.duration;
                                  if (Number.isFinite(duration)) {
                                    setManualEnd((current) => current === "30" ? String(Math.min(duration, 30)) : current);
                                  }
                                }}
                              />
                              <div className="mb-3 flex flex-wrap gap-2 text-xs">
                                <button className="text-slate-300 underline underline-offset-4" onClick={() => {
                                  if (manualVideoRef.current) {
                                    manualVideoRef.current.currentTime = Number(manualStart) || 0;
                                    void manualVideoRef.current.play();
                                  }
                                }}>Preview selected segment</button>
                                <button className="text-slate-300 underline underline-offset-4" onClick={() => {
                                  if (manualVideoRef.current) setManualStart(manualVideoRef.current.currentTime.toFixed(1));
                                }}>Set start to playhead</button>
                                <button className="text-slate-300 underline underline-offset-4" onClick={() => {
                                  if (manualVideoRef.current) setManualEnd(manualVideoRef.current.currentTime.toFixed(1));
                                }}>Set end to playhead</button>
                              </div>
                              <div className="grid gap-3 sm:grid-cols-3">
                                <label className="field-label">Start (seconds)
                                  <input className="field-input mt-1" type="number" min="0" step="0.1" value={manualStart} onChange={(event) => setManualStart(event.target.value)} />
                                </label>
                                <label className="field-label">End (seconds)
                                  <input className="field-input mt-1" type="number" min="0.1" step="0.1" max={source.duration_seconds ?? undefined} value={manualEnd} onChange={(event) => setManualEnd(event.target.value)} />
                                </label>
                                <div className="flex items-end">
                                  <button className="primary-button w-full" disabled={manualRenderBusy || !manualStart.trim() || !manualEnd.trim()} onClick={() => void createManualClip()}>
                                    {manualRenderBusy ? <LoaderCircle className="animate-spin" size={14} /> : <Clapperboard size={14} />}
                                    Render selected segment
                                  </button>
                                </div>
                              </div>
                              <p className="mt-2 text-xs text-slate-500">Selected duration: {Number.isFinite(Number(manualStart)) && Number.isFinite(Number(manualEnd)) && Number(manualEnd) > Number(manualStart) ? `${(Number(manualEnd) - Number(manualStart)).toFixed(1)} seconds` : "Invalid range"}</p>
                              {manualRender && manualRender.source_id === source.id && (
                                <div className="mt-3 border-t border-white/10 pt-3 text-xs">
                                  <div className="flex flex-wrap items-center justify-between gap-2">
                                    <span className="text-slate-300">Render {manualRender.status.toLowerCase()} {manualRender.status === "RUNNING" ? `${manualRender.progress}%` : ""}</span>
                                    {manualRender.status === "COMPLETED" && manualRender.download_url && <a className="text-lime-200 underline" href={api.renderDownloadUrl(manualRender.download_url)}>Download MP4</a>}
                                    {manualRender.status === "FAILED" && <span className="text-rose-300">{manualRender.error_message}</span>}
                                    {(manualRender.status === "PENDING" || manualRender.status === "RUNNING") && <button className="text-rose-300 underline" onClick={() => void api.cancelClipRender(manualRender.id).then(setManualRender).catch((cause: unknown) => setError(messageFor(cause)))}>Cancel</button>}
                                    {(manualRender.status === "FAILED" || manualRender.status === "CANCELLED") && <button className="text-lime-200 underline" onClick={() => void api.retryClipRender(manualRender.id).then(setManualRender).catch((cause: unknown) => setError(messageFor(cause)))}>Retry</button>}
                                  </div>
                                  {manualRender.status === "COMPLETED" && manualRender.download_url && <video className="mt-3 max-h-80 w-full bg-black" controls preload="metadata" src={api.renderDownloadUrl(manualRender.download_url)} />}
                                </div>
                              )}
                            </div>
                          )}
                          {source.error_message && (
                            <span className="basis-full text-xs text-rose-300">
                              {source.error_message}
                            </span>
                          )}
                          {source.source_type === "UPLOAD" &&
                            source.status === "UPLOADING" &&
                            source.id !== uploadingSourceId && (
                              <span className="basis-full text-xs text-slate-500">
                                Upload session is waiting for its file transfer.
                              </span>
                            )}
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            </>
          )}
        </section>

        <section className="panel mt-6" aria-labelledby="jobs-title">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">ACTIVITY</p>
              <h2 id="jobs-title" className="mt-1 text-lg font-semibold">
                Processing history
              </h2>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <label className="field-label text-xs">
                Render format
                <select
                  className="field-input mt-1 py-1"
                  value={renderSize}
                  onChange={(event) => setRenderSize(event.target.value)}
                >
                  <option value="1080x1920">Vertical 9:16</option>
                  <option value="1080x1080">Square 1:1</option>
                  <option value="1920x1080">Landscape 16:9</option>
                </select>
              </label>
              <label className="field-label text-xs">
                Candidate status
                <select
                  className="field-input mt-1 py-1"
                  value={candidateFilter}
                  onChange={(event) =>
                    setCandidateFilter(
                      event.target.value as typeof candidateFilter,
                    )
                  }
                >
                  <option value="ALL">All</option>
                  <option value="PENDING">Pending review</option>
                  <option value="KEEP">Kept</option>
                  <option value="DISCARD">Discarded</option>
                </select>
              </label>
              <label className="field-label text-xs">
                Sort candidates
                <select
                  className="field-input mt-1 py-1"
                  value={candidateSort}
                  onChange={(event) =>
                    setCandidateSort(event.target.value as typeof candidateSort)
                  }
                >
                  <option value="score">Score</option>
                  <option value="start_seconds">Start time</option>
                  <option value="duration_seconds">Duration</option>
                </select>
              </label>
              <Activity className="text-slate-500" size={18} />
            </div>
          </div>
          {loading ? (
            <LoadingRows />
          ) : jobs.length === 0 ? (
            <div className="empty-state">
              <Activity size={20} />
              <p>No processing jobs recorded.</p>
            </div>
          ) : (
            <ul className="divide-y divide-white/[0.07]">
              {jobs.map((job) => (
                <li
                  key={job.id}
                  className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3"
                >
                  <span className={`state-label ${statusColors[job.status]}`}>
                    {job.status.toLowerCase()}
                  </span>
                  <span className="min-w-0 flex-1 truncate text-sm text-slate-300">
                    {projects.find((project) => project.id === job.project_id)
                      ?.name ?? "Project removed"}
                  </span>
                  <span className="text-xs text-slate-500">
                    {job.current_stage ?? "Not started"}
                  </span>
                  <span className="text-xs tabular-nums text-slate-400">
                    {job.progress}%
                  </span>
                  <time
                    className="w-full text-xs text-slate-600 sm:w-auto"
                    dateTime={job.created_at}
                  >
                    {formatDate(job.created_at)}
                  </time>
                  {job.status === "PENDING" || job.status === "RUNNING" ? (
                    <button
                      className="text-xs text-slate-400 underline underline-offset-4 hover:text-white"
                      disabled={saving}
                      onClick={() => void cancelJob(job)}
                    >
                      Cancel
                    </button>
                  ) : null}
                  {job.error_message ? (
                    <span className="basis-full text-xs text-rose-300">
                      {job.error_message}
                    </span>
                  ) : null}
                  {job.status === "COMPLETED" && (
                    <div className="basis-full border-t border-white/[0.07] pt-3">
                      <p className="mb-2 text-xs font-medium text-slate-400">
                        Ranked clip candidates (
                        {
                          (candidatesByJob[job.id] ?? []).filter(
                            (item) =>
                              candidateFilter === "ALL" ||
                              item.review_status === candidateFilter,
                          ).length
                        }
                        )
                      </p>
                      {!candidatesByJob[job.id] ? (
                        <p className="text-xs text-slate-500">
                          Loading candidates…
                        </p>
                      ) : candidatesByJob[job.id].length === 0 ? (
                        <p className="text-xs text-slate-500">
                          No candidates met the ranking criteria.
                        </p>
                      ) : (
                        <>
                          {candidatesByJob[job.id].filter(
                            (candidate) =>
                              candidateFilter === "ALL" ||
                              candidate.review_status === candidateFilter,
                          ).length === 0 && (
                            <p className="mb-2 text-xs text-slate-500">
                              No candidates match this status filter.
                            </p>
                          )}
                          <ul className="grid gap-2 sm:grid-cols-2">
                            {[...candidatesByJob[job.id]]
                              .filter(
                                (candidate) =>
                                  candidateFilter === "ALL" ||
                                  candidate.review_status === candidateFilter,
                              )
                              .sort((left, right) => {
                                const difference =
                                  left[candidateSort] - right[candidateSort];
                                return candidateSort === "score"
                                  ? -difference
                                  : difference;
                              })
                              .map((candidate, index) => (
                                <li
                                  key={candidate.id}
                                  className="border border-white/[0.08] bg-white/[0.02] p-3"
                                >
                                  <div className="flex items-center justify-between gap-3 text-xs">
                                    <span className="font-medium text-lime-200">
                                      #{index + 1} ·{" "}
                                      {candidate.score.toFixed(2)} score
                                    </span>
                                    <span className="text-slate-500">
                                      {formatTimestamp(candidate.start_seconds)}
                                      –{formatTimestamp(candidate.end_seconds)}{" "}
                                      · {Math.round(candidate.duration_seconds)}
                                      s
                                    </span>
                                  </div>
                                  <p className="mt-2 line-clamp-3 text-sm leading-5 text-slate-300">
                                    {candidate.transcript}
                                  </p>
                                  <details className="mt-2 text-xs text-slate-400">
                                    <summary className="cursor-pointer underline underline-offset-4">
                                      Score details · {candidate.score_version}
                                    </summary>
                                    <dl className="mt-2 grid gap-1">
                                      {Object.entries(
                                        candidate.score_signals,
                                      ).map(([name, value]) => (
                                        <div
                                          key={name}
                                          className="grid grid-cols-[auto_1fr] gap-2"
                                        >
                                          <dt className="capitalize">
                                            {name.replaceAll("_", " ")} ·{" "}
                                            {value.toFixed(2)}
                                          </dt>
                                          <dd>
                                            {candidate.score_explanations[name]}
                                          </dd>
                                        </div>
                                      ))}
                                    </dl>
                                  </details>
                                  <div className="mt-3 flex items-center gap-3 text-xs">
                                    <span className="text-slate-500">
                                      {candidate.review_status.toLowerCase()}
                                    </span>
                                    <button
                                      disabled={
                                        candidate.review_status !== "PENDING"
                                      }
                                      className="ml-auto text-emerald-300 underline underline-offset-4 disabled:opacity-50"
                                      onClick={() =>
                                        void reviewCandidate(candidate, "KEEP")
                                      }
                                    >
                                      Keep
                                    </button>
                                    <button
                                      disabled={
                                        candidate.review_status !== "PENDING"
                                      }
                                      className="text-rose-300 underline underline-offset-4 disabled:opacity-50"
                                      onClick={() =>
                                        void reviewCandidate(
                                          candidate,
                                          "DISCARD",
                                        )
                                      }
                                    >
                                      Discard
                                    </button>
                                    <button
                                      className="text-sky-200 underline underline-offset-4"
                                      onClick={() => {
                                        setManualSourceId(candidate.source_id);
                                        setManualStart(candidate.start_seconds.toFixed(1));
                                        setManualEnd(candidate.end_seconds.toFixed(1));
                                        setManualRender(null);
                                        setNotice("Candidate timestamps loaded into the manual editor. Adjust them before rendering.");
                                      }}
                                    >
                                      Edit range
                                    </button>
                                    <button
                                      className="text-lime-200 underline underline-offset-4"
                                      onClick={() =>
                                        void renderCandidate(candidate)
                                      }
                                    >
                                      Render clip
                                    </button>
                                  </div>
                                  {(rendersByCandidate[candidate.id] ?? []).map(
                                    (render) => (
                                      <div
                                        key={render.id}
                                        className="mt-3 border-t border-white/[0.07] pt-2 text-xs"
                                      >
                                        <div className="flex items-center gap-3">
                                          <span className="text-slate-400">
                                            Render ·{" "}
                                            {render.status.toLowerCase()}{" "}
                                            {render.status === "RUNNING"
                                              ? `${render.progress}%`
                                              : ""}
                                          </span>
                                          {render.status === "COMPLETED" &&
                                            render.download_url && (
                                              <a
                                                className="ml-auto text-lime-200 underline"
                                                href={api.renderDownloadUrl(
                                                  render.download_url,
                                                )}
                                              >
                                                Download MP4
                                              </a>
                                            )}
                                          {(render.status === "PENDING" ||
                                            render.status === "RUNNING") && (
                                            <button
                                              className="ml-auto text-rose-300 underline"
                                              onClick={() =>
                                                void cancelRender(render)
                                              }
                                            >
                                              Cancel
                                            </button>
                                          )}
                                          {(render.status === "FAILED" ||
                                            render.status === "CANCELLED") && (
                                            <button
                                              className="ml-auto text-lime-200 underline"
                                              onClick={() =>
                                                void retryRender(render)
                                              }
                                            >
                                              Retry render
                                            </button>
                                          )}
                                        </div>
                                        {render.status === "COMPLETED" &&
                                          render.download_url && (
                                            <video
                                              className="mt-2 max-h-80 w-full bg-black"
                                              controls
                                              preload="metadata"
                                              src={api.renderDownloadUrl(
                                                render.download_url,
                                              )}
                                            />
                                          )}
                                        {render.error_message && (
                                          <p className="mt-1 text-rose-300">
                                            {render.error_message}
                                          </p>
                                        )}
                                      </div>
                                    ),
                                  )}
                                </li>
                              ))}
                          </ul>
                        </>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>

        <footer className="mt-8 flex flex-wrap items-center justify-between gap-2 border-t border-white/10 pt-4 text-xs text-slate-600">
          <span>ClipForge AI · Local workspace</span>
          <span>
            {dashboard?.processing_available
              ? "Processing enabled"
              : "Processing setup pending"}
          </span>
        </footer>
      </div>
    </main>
  );
}

function Metric({
  label,
  value,
  icon,
}: {
  label: string;
  value: string;
  icon: React.ReactNode;
}) {
  return (
    <div className="metric-cell">
      <div className="flex items-center justify-between text-slate-500">
        <span className="text-xs">{label}</span>
        {icon}
      </div>
      <p className="mt-3 text-2xl font-semibold tracking-tight text-slate-100">
        {value}
      </p>
    </div>
  );
}

function LoadingRows() {
  return (
    <div className="space-y-3 py-2" aria-label="Loading projects" role="status">
      <span className="sr-only">Loading</span>
      {[0, 1, 2].map((row) => (
        <div key={row} className="h-12 animate-pulse bg-white/[0.035]" />
      ))}
    </div>
  );
}
