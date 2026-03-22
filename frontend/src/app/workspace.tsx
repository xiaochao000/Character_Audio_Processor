import {
  Dispatch,
  FormEvent,
  ReactNode,
  SetStateAction,
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  Character,
  EnvironmentInfo,
  Episode,
  ExportBundle,
  Job,
  Project,
  Segment,
  api,
  websocketUrl,
} from "../api/client";
import { StageKey } from "./catalog";

const DEFAULT_PROJECT_FORM = {
  name: "",
  seed_url: "",
  anime_title: "",
  source_scope: "playlist_or_channel",
};

const DEFAULT_CHARACTER_FORM = {
  name: "",
  threshold_accept: "0.78",
  threshold_review: "0.65",
};

const PROJECT_STORAGE_KEY = "character-audio-processor.project";

export type ProjectFormState = typeof DEFAULT_PROJECT_FORM;
export type CharacterFormState = typeof DEFAULT_CHARACTER_FORM;

export type LogEntry = {
  id: string;
  message: string;
  createdAt: string;
};

type StageSummary = {
  value: string;
  hint: string;
};

type OverviewCard = {
  title: string;
  value: string;
  hint: string;
};

type UpdateSegmentPayload = Partial<Pick<Segment, "assigned_character_id" | "quality_grade" | "review_state" | "notes">>;

type WorkspaceContextValue = {
  environment: EnvironmentInfo | null;
  projects: Project[];
  selectedProjectId: number | null;
  setSelectedProjectId: (projectId: number | null) => void;
  selectedProject: Project | null;
  episodes: Episode[];
  jobs: Job[];
  characters: Character[];
  segments: Segment[];
  exports: ExportBundle[];
  logs: LogEntry[];
  errorMessage: string | null;
  busy: boolean;
  projectForm: ProjectFormState;
  setProjectForm: Dispatch<SetStateAction<ProjectFormState>>;
  characterForm: CharacterFormState;
  setCharacterForm: Dispatch<SetStateAction<CharacterFormState>>;
  segmentReviewFilter: string;
  setSegmentReviewFilter: Dispatch<SetStateAction<string>>;
  segmentCharacterFilter: number | null;
  setSegmentCharacterFilter: Dispatch<SetStateAction<number | null>>;
  selectedEpisodeId: number | null;
  setSelectedEpisodeId: Dispatch<SetStateAction<number | null>>;
  selectedSegmentId: number | null;
  setSelectedSegmentId: Dispatch<SetStateAction<number | null>>;
  currentEpisode: Episode | null;
  currentDownloadingEpisode: Episode | null;
  selectedSegment: Segment | null;
  pendingEpisodes: Episode[];
  completedEpisodes: Episode[];
  episodeTitleById: Map<number, string>;
  segmentSummary: {
    accepted: number;
    needsReview: number;
    rejected: number;
  };
  stageSummaries: Record<StageKey, StageSummary>;
  overviewCards: OverviewCard[];
  createProject: (event?: FormEvent<HTMLFormElement>) => Promise<Project | undefined>;
  queueDiscovery: () => Promise<void>;
  startSequentialDownload: () => Promise<void>;
  pauseDownloads: () => Promise<void>;
  resumeDownloads: () => Promise<void>;
  runPipeline: () => Promise<void>;
  queueExport: () => Promise<void>;
  prioritizeEpisodeDownload: (episode: Episode) => Promise<void>;
  uploadEpisodeAudio: (file: File) => Promise<void>;
  createCharacter: (event?: FormEvent<HTMLFormElement>) => Promise<Character | undefined>;
  uploadCharacterReference: (characterId: number, file: File) => Promise<void>;
  updateSegment: (segmentId: number, payload: UpdateSegmentPayload) => Promise<void>;
  trimSegment: (segmentId: number, startOffset: number, endOffset: number) => Promise<void>;
  splitSegment: (segmentId: number, splitOffset: number) => Promise<Segment | undefined>;
  refreshSelectedProject: () => Promise<void>;
};

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

function readStoredProjectId() {
  if (typeof window === "undefined") return null;
  const rawValue = window.localStorage.getItem(PROJECT_STORAGE_KEY);
  if (!rawValue) return null;
  const parsed = Number(rawValue);
  return Number.isFinite(parsed) ? parsed : null;
}

function buildEventMessage(payload: Record<string, unknown>) {
  switch (payload.type) {
    case "episode.download.started":
      return `开始下载：${String(payload.title ?? "")}`;
    case "episode.download.completed":
      return `下载完成：${String(payload.title ?? "")}`;
    case "episode.download.interrupted":
      return "当前下载已被中断，队列会按最新优先级继续。";
    case "episode.download.failed":
      return `下载失败：${String(payload.title ?? "")} ${String(payload.error ?? "")}`.trim();
    case "job.updated":
      return payload.detail ? String(payload.detail) : null;
    case "job.failed":
      return `任务失败：${String(payload.error ?? "")}`;
    case "job.succeeded":
      return `任务完成：${String(payload.stage ?? "")}`;
    default:
      return null;
  }
}

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [environment, setEnvironment] = useState<EnvironmentInfo | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectIdState] = useState<number | null>(() => readStoredProjectId());
  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [characters, setCharacters] = useState<Character[]>([]);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [exports, setExports] = useState<ExportBundle[]>([]);
  const [selectedEpisodeId, setSelectedEpisodeId] = useState<number | null>(null);
  const [selectedSegmentId, setSelectedSegmentId] = useState<number | null>(null);
  const [projectForm, setProjectForm] = useState<ProjectFormState>(DEFAULT_PROJECT_FORM);
  const [characterForm, setCharacterForm] = useState<CharacterFormState>(DEFAULT_CHARACTER_FORM);
  const [segmentReviewFilter, setSegmentReviewFilter] = useState("");
  const [segmentCharacterFilter, setSegmentCharacterFilter] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [logs, setLogs] = useState<LogEntry[]>([]);

  const selectedProject = useMemo(
    () => projects.find((project) => project.id === selectedProjectId) ?? null,
    [projects, selectedProjectId],
  );

  const currentDownloadingEpisode = useMemo(
    () => episodes.find((episode) => episode.download_status === "downloading") ?? null,
    [episodes],
  );

  const currentEpisode = useMemo(() => {
    const selected = episodes.find((episode) => episode.id === selectedEpisodeId);
    if (selected) return selected;
    if (currentDownloadingEpisode) return currentDownloadingEpisode;
    return episodes[0] ?? null;
  }, [currentDownloadingEpisode, episodes, selectedEpisodeId]);

  const selectedSegment = useMemo(() => {
    const selected = segments.find((segment) => segment.id === selectedSegmentId);
    if (selected) return selected;
    return segments[0] ?? null;
  }, [segments, selectedSegmentId]);

  const pendingEpisodes = useMemo(
    () => episodes.filter((episode) => episode.download_status !== "done"),
    [episodes],
  );

  const completedEpisodes = useMemo(
    () => episodes.filter((episode) => episode.download_status === "done"),
    [episodes],
  );

  const episodeTitleById = useMemo(
    () => new Map(episodes.map((episode) => [episode.id, episode.title])),
    [episodes],
  );

  const segmentSummary = useMemo(() => {
    const accepted = segments.filter((segment) => segment.review_state === "accepted").length;
    const needsReview = segments.filter((segment) => segment.review_state === "needs_review").length;
    const rejected = segments.filter((segment) => segment.review_state === "rejected").length;
    return { accepted, needsReview, rejected };
  }, [segments]);

  const stageSummaries = useMemo<Record<StageKey, StageSummary>>(
    () => ({
      download: {
        value: `${completedEpisodes.length}/${episodes.length || 0}`,
        hint: currentDownloadingEpisode ? `当前正在下载 ${currentDownloadingEpisode.title}` : "待下载剧集可插队进入队列头部。",
      },
      process: {
        value: `${jobs.filter((job) => job.status === "running").length} 个运行中`,
        hint: completedEpisodes.length === 0 ? "先完成音频下载再启动整批处理。" : "处理阶段独立成页，方便持续观测流水线。",
      },
      characters: {
        value: `${characters.length} 个角色`,
        hint: characters.length === 0 ? "至少创建 1 个角色并上传参考音频。" : "支持追加多段参考音频更新角色中心。",
      },
      review: {
        value: `${segmentSummary.needsReview} 段待复核`,
        hint: segments.length === 0 ? "处理完成后，这里会显示自动切分出的角色片段。" : `已采纳 ${segmentSummary.accepted} 段，已拒绝 ${segmentSummary.rejected} 段。`,
      },
      export: {
        value: `${exports.length} 次导出`,
        hint: segmentSummary.accepted === 0 ? "至少采纳 1 段片段后才能导出。" : "导出会生成 manifest.json 与 segments.csv。",
      },
    }),
    [
      characters.length,
      completedEpisodes.length,
      currentDownloadingEpisode,
      episodes.length,
      exports.length,
      jobs,
      segmentSummary.accepted,
      segmentSummary.needsReview,
      segmentSummary.rejected,
      segments.length,
    ],
  );

  const overviewCards = useMemo<OverviewCard[]>(
    () => [
      {
        title: "剧集发现",
        value: `${episodes.length} 集`,
        hint: episodes.length > 0 ? "已列出候选剧集" : "输入种子链接后自动探测整季。",
      },
      {
        title: "音频下载",
        value: `${completedEpisodes.length}/${episodes.length || 0}`,
        hint: currentDownloadingEpisode ? `当前：${currentDownloadingEpisode.title}` : "支持插队、暂停、继续。",
      },
      {
        title: "预处理与切分",
        value: `${episodes.filter((episode) => episode.process_status !== "pending").length} 集`,
        hint: "统一标准化、人声分离、去噪和切片。",
      },
      {
        title: "角色片段",
        value: `${segments.length} 段`,
        hint: `已采纳 ${segmentSummary.accepted}，待复核 ${segmentSummary.needsReview}`,
      },
    ],
    [completedEpisodes.length, currentDownloadingEpisode, episodes, segmentSummary.accepted, segmentSummary.needsReview, segments.length],
  );

  function setSelectedProjectId(projectId: number | null) {
    setSelectedProjectIdState(projectId);
  }

  function pushLog(message: string) {
    setLogs((current) => [
      {
        id: `${Date.now()}-${Math.random()}`,
        message,
        createdAt: new Date().toISOString(),
      },
      ...current.slice(0, 79),
    ]);
  }

  async function loadProjects(preferredProjectId?: number | null) {
    const data = await api.listProjects();
    setProjects(data);
    setSelectedProjectIdState((current) => {
      const nextSelection = preferredProjectId ?? current ?? readStoredProjectId();
      if (nextSelection && data.some((project) => project.id === nextSelection)) {
        return nextSelection;
      }
      return data[0]?.id ?? null;
    });
  }

  async function loadProjectBase(projectId: number) {
    const [episodeData, jobData, characterData, exportData] = await Promise.all([
      api.listEpisodes(projectId),
      api.listJobs(projectId),
      api.listCharacters(projectId),
      api.listExports(projectId),
    ]);
    setEpisodes(episodeData);
    setJobs(jobData);
    setCharacters(characterData);
    setExports(exportData);
    setSelectedEpisodeId((current) => {
      if (current && episodeData.some((episode) => episode.id === current)) {
        return current;
      }
      return episodeData[0]?.id ?? null;
    });
  }

  async function loadSegments(projectId: number, reviewState = segmentReviewFilter, characterId = segmentCharacterFilter) {
    const segmentData = await api.listSegments(projectId, reviewState || undefined, characterId ?? undefined);
    setSegments(segmentData);
    setSelectedSegmentId((current) => {
      if (current && segmentData.some((segment) => segment.id === current)) {
        return current;
      }
      return segmentData[0]?.id ?? null;
    });
  }

  async function refreshProject(projectId: number) {
    await Promise.all([loadProjects(projectId), loadProjectBase(projectId), loadSegments(projectId)]);
  }

  async function runAction<T>(action: () => Promise<T>) {
    setBusy(true);
    setErrorMessage(null);
    try {
      return await action();
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : String(error));
      return undefined;
    } finally {
      setBusy(false);
    }
  }

  async function createProject(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    return runAction(async () => {
      const project = await api.createProject(projectForm);
      setProjectForm(DEFAULT_PROJECT_FORM);
      setSelectedProjectIdState(project.id);
      await api.queueDiscovery(project.id);
      pushLog(`项目“${project.name}”已创建，开始自动发现整季剧集。`);
      await refreshProject(project.id);
      return project;
    });
  }

  async function queueDiscovery() {
    if (!selectedProjectId) return;
    await runAction(async () => {
      await api.queueDiscovery(selectedProjectId);
      pushLog("已重新发起剧集发现。");
      await refreshProject(selectedProjectId);
    });
  }

  async function startSequentialDownload() {
    if (!selectedProjectId) return;
    await runAction(async () => {
      await api.startProjectDownloads(selectedProjectId);
      pushLog("已启动顺序下载。");
      await refreshProject(selectedProjectId);
    });
  }

  async function pauseDownloads() {
    if (!selectedProjectId) return;
    await runAction(async () => {
      await api.pauseProjectDownloads(selectedProjectId);
      pushLog("下载队列已暂停。");
      await refreshProject(selectedProjectId);
    });
  }

  async function resumeDownloads() {
    if (!selectedProjectId) return;
    await runAction(async () => {
      await api.resumeProjectDownloads(selectedProjectId);
      pushLog("下载队列已继续。");
      await refreshProject(selectedProjectId);
    });
  }

  async function runPipeline() {
    if (!selectedProjectId) return;
    await runAction(async () => {
      await api.queuePipeline(selectedProjectId);
      pushLog("已启动全流程处理。");
      await refreshProject(selectedProjectId);
    });
  }

  async function queueExport() {
    if (!selectedProjectId) return;
    await runAction(async () => {
      await api.queueExport(selectedProjectId);
      pushLog("已发起导出任务。");
      await refreshProject(selectedProjectId);
    });
  }

  async function prioritizeEpisodeDownload(episode: Episode) {
    if (!selectedProjectId || episode.download_status === "done") return;
    await runAction(async () => {
      await api.prioritizeEpisodeDownload(selectedProjectId, episode.id);
      pushLog(`已将《${episode.title}》插队到当前下载位置。下载完成后会从下一集继续。`);
      await refreshProject(selectedProjectId);
    });
  }

  async function uploadEpisodeAudio(file: File) {
    if (!selectedProjectId) return;
    await runAction(async () => {
      await api.uploadEpisodeAudio(selectedProjectId, file);
      pushLog(`已导入本地音频：${file.name}`);
      await refreshProject(selectedProjectId);
    });
  }

  async function createCharacter(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    if (!selectedProjectId) return undefined;
    return runAction(async () => {
      const character = await api.createCharacter(selectedProjectId, {
        name: characterForm.name,
        threshold_accept: Number(characterForm.threshold_accept),
        threshold_review: Number(characterForm.threshold_review),
      });
      setCharacterForm(DEFAULT_CHARACTER_FORM);
      pushLog("角色已创建，请继续上传参考音频。");
      await refreshProject(selectedProjectId);
      return character;
    });
  }

  async function uploadCharacterReference(characterId: number, file: File) {
    if (!selectedProjectId) return;
    await runAction(async () => {
      await api.uploadCharacterReference(characterId, file);
      pushLog(`已为角色上传参考音频：${file.name}`);
      await refreshProject(selectedProjectId);
    });
  }

  async function updateSegment(segmentId: number, payload: UpdateSegmentPayload) {
    if (!selectedProjectId) return;
    await runAction(async () => {
      await api.updateSegment(segmentId, payload);
      await refreshProject(selectedProjectId);
    });
  }

  async function trimSegment(segmentId: number, startOffset: number, endOffset: number) {
    if (!selectedProjectId) return;
    await runAction(async () => {
      await api.trimSegment(segmentId, { start_offset: startOffset, end_offset: endOffset });
      pushLog(`片段 ${segmentId} 已裁边保存。`);
      await refreshProject(selectedProjectId);
    });
  }

  async function splitSegment(segmentId: number, splitOffset: number) {
    if (!selectedProjectId) return undefined;
    return runAction(async () => {
      const created = await api.splitSegment(segmentId, { split_offset: splitOffset });
      setSelectedSegmentId(created.id);
      pushLog(`片段 ${segmentId} 已按游标切分。`);
      await refreshProject(selectedProjectId);
      return created;
    });
  }

  async function refreshSelectedProject() {
    if (!selectedProjectId) return;
    await refreshProject(selectedProjectId);
  }

  useEffect(() => {
    void (async () => {
      try {
        const env = await api.getEnvironment();
        setEnvironment(env);
        await loadProjects();
      } catch (error) {
        setErrorMessage(error instanceof Error ? error.message : String(error));
      }
    })();
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (selectedProjectId === null) {
      window.localStorage.removeItem(PROJECT_STORAGE_KEY);
      return;
    }
    window.localStorage.setItem(PROJECT_STORAGE_KEY, String(selectedProjectId));
  }, [selectedProjectId]);

  useEffect(() => {
    if (!selectedProjectId) {
      setEpisodes([]);
      setJobs([]);
      setCharacters([]);
      setSegments([]);
      setExports([]);
      return;
    }
    void (async () => {
      try {
        await Promise.all([loadProjectBase(selectedProjectId), loadSegments(selectedProjectId)]);
      } catch (error) {
        setErrorMessage(error instanceof Error ? error.message : String(error));
      }
    })();
  }, [selectedProjectId]);

  useEffect(() => {
    if (!selectedProjectId) return;
    void loadSegments(selectedProjectId).catch((error) => {
      setErrorMessage(error instanceof Error ? error.message : String(error));
    });
  }, [selectedProjectId, segmentCharacterFilter, segmentReviewFilter]);

  useEffect(() => {
    const socket = new WebSocket(websocketUrl());
    socket.onmessage = (event) => {
      const payload = JSON.parse(event.data) as Record<string, unknown>;
      const payloadProjectId = typeof payload.project_id === "number" ? payload.project_id : null;
      const eventMessage = buildEventMessage(payload);
      if (eventMessage && (!selectedProjectId || payloadProjectId === selectedProjectId || payloadProjectId === null)) {
        pushLog(eventMessage);
      }
      if (selectedProjectId && (payloadProjectId === selectedProjectId || payloadProjectId === null)) {
        void refreshProject(selectedProjectId).catch(() => undefined);
      } else if (!selectedProjectId) {
        void loadProjects().catch(() => undefined);
      }
    };
    return () => socket.close();
  }, [selectedProjectId, segmentCharacterFilter, segmentReviewFilter]);

  const value: WorkspaceContextValue = {
    environment,
    projects,
    selectedProjectId,
    setSelectedProjectId,
    selectedProject,
    episodes,
    jobs,
    characters,
    segments,
    exports,
    logs,
    errorMessage,
    busy,
    projectForm,
    setProjectForm,
    characterForm,
    setCharacterForm,
    segmentReviewFilter,
    setSegmentReviewFilter,
    segmentCharacterFilter,
    setSegmentCharacterFilter,
    selectedEpisodeId,
    setSelectedEpisodeId,
    selectedSegmentId,
    setSelectedSegmentId,
    currentEpisode,
    currentDownloadingEpisode,
    selectedSegment,
    pendingEpisodes,
    completedEpisodes,
    episodeTitleById,
    segmentSummary,
    stageSummaries,
    overviewCards,
    createProject,
    queueDiscovery,
    startSequentialDownload,
    pauseDownloads,
    resumeDownloads,
    runPipeline,
    queueExport,
    prioritizeEpisodeDownload,
    uploadEpisodeAudio,
    createCharacter,
    uploadCharacterReference,
    updateSegment,
    trimSegment,
    splitSegment,
    refreshSelectedProject,
  };

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace() {
  const context = useContext(WorkspaceContext);
  if (!context) {
    throw new Error("useWorkspace must be used within a WorkspaceProvider");
  }
  return context;
}
