import { Link } from "react-router-dom";

import { formatDate, formatPercent, getJobStatusLabel } from "../../app/catalog";
import { useWorkspace } from "../../app/workspace";
import { ActivityLog } from "../../components/ActivityLog";
import { SectionCard } from "../../components/SectionCard";

const processingStages = [
  { key: "discover", label: "发现剧集" },
  { key: "download", label: "下载音频" },
  { key: "normalize", label: "标准化" },
  { key: "separate", label: "人声分离" },
  { key: "denoise", label: "去噪" },
  { key: "vad", label: "VAD 检测" },
  { key: "segment", label: "切句" },
  { key: "embed", label: "嵌入提取" },
  { key: "identify", label: "角色识别" },
  { key: "score", label: "质量评分" },
  { key: "export", label: "导出" },
];

export function ProcessStagePage() {
  const {
    completedEpisodes,
    episodes,
    exports,
    jobs,
    logs,
    errorMessage,
    busy,
    runPipeline,
    stageSummaries,
    segments,
  } = useWorkspace();

  function getStageState(stageName: string) {
    const runningJob = jobs.find((job) => job.status === "running" && job.stage === stageName);
    if (runningJob) {
      return {
        className: "stage-chip stage-chip--active",
        text: runningJob.detail ?? "处理中",
      };
    }

    const completed =
      stageName === "discover"
        ? episodes.length > 0
        : stageName === "download"
          ? completedEpisodes.length > 0
          : stageName === "segment"
            ? episodes.some((episode) => episode.process_status !== "pending")
            : stageName === "identify" || stageName === "score" || stageName === "embed"
              ? segments.length > 0
              : stageName === "export"
                ? exports.length > 0
                : jobs.some((job) => job.status === "succeeded" && job.stage === stageName);

    return {
      className: completed ? "stage-chip stage-chip--done" : "stage-chip",
      text: completed ? "已完成" : "待执行",
    };
  }

  return (
    <div className="stage-page">
      <SectionCard
        title="处理总览"
        subtitle="这页聚焦整个任务流水线，不再和下载、角色、复核混在同一个大组件里。"
        actions={
          <div className="section-actions">
            <button disabled={busy || completedEpisodes.length === 0} type="button" onClick={() => void runPipeline()}>
              运行全流程
            </button>
            <Link className="ghost-link" to="/workspace/review">
              查看复核结果
            </Link>
          </div>
        }
      >
        <div className="stage-page__headline-grid">
          <div className="hero-stat-card">
            <span>处理状态</span>
            <strong>{stageSummaries.process.value}</strong>
            <p>{stageSummaries.process.hint}</p>
          </div>
          <div className="hero-stat-card">
            <span>已下载剧集</span>
            <strong>{completedEpisodes.length}</strong>
            <p>至少 1 集下载完成后即可启动整批处理。</p>
          </div>
          <div className="hero-stat-card">
            <span>已产出片段</span>
            <strong>{segments.length}</strong>
            <p>片段出现后可切到 `/workspace/review` 做人工复核。</p>
          </div>
        </div>
      </SectionCard>

      <SectionCard title="阶段拓扑" subtitle="按照需求草案的固定顺序展示，便于后续把每个阶段做成独立可重试任务。">
        <div className="stage-grid stage-grid--pipeline">
          {processingStages.map((stage) => {
            const state = getStageState(stage.key);
            return (
              <div key={stage.key} className={state.className}>
                <div className="stage-chip__title">{stage.label}</div>
                <div className="stage-chip__body">{state.text}</div>
              </div>
            );
          })}
        </div>
      </SectionCard>

      <SectionCard title="任务进度" subtitle="保留作业明细，但把视图聚焦为独立阶段面板。">
        <div className="job-list">
          {jobs.slice(0, 12).map((job) => (
            <div key={job.id} className="job-item">
              <div className="job-item__title">
                <strong>{job.stage || job.job_type}</strong>
                <span>{getJobStatusLabel(job.status)}</span>
              </div>
              <div className="job-item__meta">
                <span>{formatPercent(job.progress)}</span>
                <span>{job.detail ?? job.error_message ?? "等待中"}</span>
                <span>{formatDate(job.created_at)}</span>
              </div>
            </div>
          ))}
          {jobs.length === 0 ? <div className="empty-note">当前项目还没有任务记录。</div> : null}
        </div>
      </SectionCard>

      <ActivityLog errorMessage={errorMessage} logs={logs} />
    </div>
  );
}
