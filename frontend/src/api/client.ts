export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000/api";
export const API_ORIGIN = API_BASE_URL.replace(/\/api\/?$/, "");

export type EnvironmentInfo = {
  python_version: string;
  ffmpeg_available: boolean;
  yt_dlp_available: boolean;
  demucs_available: boolean;
  gpu_hint: boolean;
};

export type Project = {
  id: number;
  name: string;
  seed_url: string;
  anime_title: string | null;
  source_scope: string;
  status: string;
  created_at: string;
  updated_at: string;
};

export type Episode = {
  id: number;
  youtube_id: string;
  title: string;
  source_url: string;
  sort_index: number;
  download_status: string;
  process_status: string;
  raw_audio_path: string | null;
  denoised_audio_path: string | null;
  metadata_json: Record<string, unknown>;
};

export type ReferenceAudio = {
  id: number;
  original_filename: string;
  file_path: string;
  duration_seconds: number;
  created_at: string;
};

export type Character = {
  id: number;
  project_id: number;
  name: string;
  threshold_accept: number;
  threshold_review: number;
  embedding_json: number[] | null;
  references: ReferenceAudio[];
  created_at: string;
  updated_at: string;
};

export type Segment = {
  id: number;
  project_id: number;
  episode_id: number;
  predicted_character_id: number | null;
  assigned_character_id: number | null;
  file_path: string;
  start_seconds: number;
  end_seconds: number;
  duration_seconds: number;
  match_score: number;
  quality_score: number;
  quality_grade: string;
  review_state: string;
  notes: string | null;
  is_active: boolean;
  updated_at: string;
};

export type Job = {
  id: number;
  project_id: number | null;
  job_type: string;
  status: string;
  stage: string;
  progress: number;
  detail: string | null;
  error_message: string | null;
  payload_json: Record<string, unknown>;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
};

export type ExportBundle = {
  id: number;
  project_id: number;
  export_dir: string;
  manifest_path: string;
  csv_path: string;
  created_at: string;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, init);
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.detail ?? `Request failed: ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export function websocketUrl(): string {
  return `${API_ORIGIN.replace(/^http/, "ws")}/ws/jobs`;
}

export function mediaUrlFromPath(filePath: string): string {
  const normalized = filePath.replace(/\\/g, "/");
  const marker = "/runtime_data/";
  const markerIndex = normalized.lastIndexOf(marker);
  if (markerIndex === -1) return "";
  const relative = normalized.slice(markerIndex + marker.length);
  return `${API_ORIGIN}/media/${relative}`;
}

export const api = {
  getEnvironment: () => request<EnvironmentInfo>("/environment"),
  listProjects: () => request<Project[]>("/projects"),
  createProject: (payload: { name: string; seed_url: string; anime_title?: string; source_scope: string }) =>
    request<Project>("/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  listEpisodes: (projectId: number) => request<Episode[]>(`/projects/${projectId}/episodes`),
  queueDiscovery: (projectId: number) => request<Job>(`/projects/${projectId}/discover`, { method: "POST" }),
  startProjectDownloads: (projectId: number) => request<Job>(`/projects/${projectId}/downloads/start`, { method: "POST" }),
  pauseProjectDownloads: (projectId: number) => request<Project>(`/projects/${projectId}/downloads/pause`, { method: "POST" }),
  resumeProjectDownloads: (projectId: number) => request<Job>(`/projects/${projectId}/downloads/resume`, { method: "POST" }),
  prioritizeEpisodeDownload: (projectId: number, episodeId: number) =>
    request<Job>(`/projects/${projectId}/episodes/${episodeId}/download`, { method: "POST" }),
  uploadEpisodeAudio: async (projectId: number, file: File, title?: string) => {
    const formData = new FormData();
    formData.append("file", file);
    if (title) {
      formData.append("title", title);
    }
    return request<Episode>(`/projects/${projectId}/episodes/upload`, {
      method: "POST",
      body: formData,
    });
  },
  queuePipeline: (projectId: number) => request<Job>(`/projects/${projectId}/pipeline`, { method: "POST" }),
  queueExport: (projectId: number) => request<Job>(`/projects/${projectId}/export`, { method: "POST" }),
  listJobs: (projectId: number) => request<Job[]>(`/projects/${projectId}/jobs`),
  listCharacters: (projectId: number) => request<Character[]>(`/projects/${projectId}/characters`),
  createCharacter: (projectId: number, payload: { name: string; threshold_accept: number; threshold_review: number }) =>
    request<Character>(`/projects/${projectId}/characters`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  uploadCharacterReference: async (characterId: number, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return request<Character>(`/characters/${characterId}/references`, {
      method: "POST",
      body: formData,
    });
  },
  listSegments: (projectId: number, reviewState?: string, characterId?: number) => {
    const query = new URLSearchParams();
    if (reviewState) query.set("review_state", reviewState);
    if (characterId) query.set("character_id", String(characterId));
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return request<Segment[]>(`/projects/${projectId}/segments${suffix}`);
  },
  updateSegment: (segmentId: number, payload: Partial<Pick<Segment, "assigned_character_id" | "quality_grade" | "review_state" | "notes">>) =>
    request<Segment>(`/segments/${segmentId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  trimSegment: (segmentId: number, payload: { start_offset: number; end_offset: number }) =>
    request<Segment>(`/segments/${segmentId}/trim`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  splitSegment: (segmentId: number, payload: { split_offset: number }) =>
    request<Segment>(`/segments/${segmentId}/split`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  mergeSegments: (segmentIds: number[]) =>
    request<Segment>("/segments/merge", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ segment_ids: segmentIds }),
    }),
  listExports: (projectId: number) => request<ExportBundle[]>(`/projects/${projectId}/exports`),
};
