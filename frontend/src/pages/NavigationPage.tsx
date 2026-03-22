import { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { getProjectStatusLabel, stageDefinitions } from "../app/catalog";
import { useWorkspace } from "../app/workspace";
import { SectionCard } from "../components/SectionCard";

export function NavigationPage() {
  const navigate = useNavigate();
  const {
    environment,
    projects,
    selectedProject,
    selectedProjectId,
    setSelectedProjectId,
    projectForm,
    setProjectForm,
    createProject,
    overviewCards,
    stageSummaries,
    segmentSummary,
    characters,
    completedEpisodes,
    exports,
    busy,
  } = useWorkspace();

  async function handleCreateProject(event: FormEvent<HTMLFormElement>) {
    const project = await createProject(event);
    if (project) {
      navigate("/workspace/download");
    }
  }

  return (
    <div className="route-hub">
      <section className="route-hub__hero">
        <div className="route-hub__copy">
          <span className="eyebrow">Local Service + Web UI</span>
          <h1>动画角色语音数据集自动化平台</h1>
          <p>
            根路由现在专门作为导航页使用。用户先在这里创建或切换项目，再进入带后缀的阶段 URL，例如
            <code>/workspace/download</code>、<code>/workspace/process</code>、<code>/workspace/review</code>。
          </p>

          <div className="flow-strip">
            {stageDefinitions.map((stage) => (
              <Link key={stage.key} className="flow-strip__item" data-tone={stage.key} to={stage.path}>
                <strong>{stage.label}</strong>
                <span>{stage.routeSuffix}</span>
              </Link>
            ))}
          </div>
        </div>

        <div className="route-hub__status-card">
          <div className="status-card__eyebrow">运行环境</div>
          <div className="infra-grid">
            <div className="infra-item">
              <span>Python</span>
              <strong>{environment?.python_version ?? "-"}</strong>
            </div>
            <div className="infra-item">
              <span>ffmpeg</span>
              <strong>{environment?.ffmpeg_available ? "已就绪" : "缺失"}</strong>
            </div>
            <div className="infra-item">
              <span>yt-dlp</span>
              <strong>{environment?.yt_dlp_available ? "已就绪" : "缺失"}</strong>
            </div>
            <div className="infra-item">
              <span>GPU</span>
              <strong>{environment?.gpu_hint ? "已检测到" : "未检测到"}</strong>
            </div>
          </div>
        </div>
      </section>

      <section className="route-hub__grid">
        <SectionCard
          title="项目入口"
          subtitle="创建项目后，从导航页分流到不同阶段。下载页保留原有三栏工作台，其他阶段拆为独立路由。"
          actions={
            <select
              aria-label="切换当前项目"
              className="project-picker project-picker--compact"
              value={selectedProjectId ?? ""}
              onChange={(event) => setSelectedProjectId(event.target.value ? Number(event.target.value) : null)}
            >
              <option value="">选择已有项目</option>
              {projects.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.name}
                </option>
              ))}
            </select>
          }
        >
          <div className="launcher-layout">
            <form className="project-launcher" onSubmit={(event) => void handleCreateProject(event)}>
              <input
                name="project_name"
                placeholder="项目名称"
                value={projectForm.name}
                onChange={(event) => setProjectForm((current) => ({ ...current, name: event.target.value }))}
              />
              <input
                name="seed_url"
                placeholder="输入任意一集的 YouTube 链接"
                value={projectForm.seed_url}
                onChange={(event) => setProjectForm((current) => ({ ...current, seed_url: event.target.value }))}
              />
              <input
                name="anime_title"
                placeholder="动画名（可选）"
                value={projectForm.anime_title}
                onChange={(event) => setProjectForm((current) => ({ ...current, anime_title: event.target.value }))}
              />
              <select
                name="source_scope"
                value={projectForm.source_scope}
                onChange={(event) => setProjectForm((current) => ({ ...current, source_scope: event.target.value }))}
              >
                <option value="playlist_or_channel">优先同播放列表 / 同频道</option>
              </select>
              <button disabled={busy || !projectForm.name || !projectForm.seed_url} type="submit">
                创建并进入下载阶段
              </button>
            </form>

            <div className="project-spotlight">
              <div className="project-spotlight__title">当前项目</div>
              {selectedProject ? (
                <>
                  <h3>{selectedProject.name}</h3>
                  <p>{selectedProject.anime_title ?? "未填写动画名"}</p>
                  <div className="project-spotlight__meta">
                    <span>状态 {getProjectStatusLabel(selectedProject.status)}</span>
                    <span>{completedEpisodes.length} 集已下载</span>
                    <span>{segmentSummary.accepted} 段已采纳</span>
                    <span>{exports.length} 次导出</span>
                  </div>
                  <div className="project-spotlight__actions">
                    <Link className="ghost-link ghost-link--filled" to="/workspace/download">
                      继续到下载阶段
                    </Link>
                    <Link className="ghost-link" to="/workspace/review">
                      打开复核阶段
                    </Link>
                  </div>
                </>
              ) : (
                <div className="empty-note">尚未选择项目。创建项目后，阶段页会根据后缀路由独立打开。</div>
              )}
            </div>
          </div>
        </SectionCard>

        <SectionCard title="项目概览" subtitle="沿用旧版下载页的关键指标，并把它们前置到导航页，便于决定先进入哪个阶段。">
          <div className="summary-grid summary-grid--hub">
            {overviewCards.map((card) => (
              <div key={card.title} className="summary-card">
                <div className="summary-card__title">{card.title}</div>
                <div className="summary-card__value">{card.value}</div>
                <div className="summary-card__hint">{card.hint}</div>
              </div>
            ))}
          </div>
        </SectionCard>
      </section>

      <section className="route-stage-grid">
        {stageDefinitions.map((stage) => (
          <article key={stage.key} className="route-card" data-tone={stage.key}>
            <div className="route-card__header">
              <div>
                <div className="route-card__eyebrow">阶段路由</div>
                <h3>{stage.label}</h3>
              </div>
              <code>{stage.routeSuffix}</code>
            </div>
            <p className="route-card__description">{stage.description}</p>
            <div className="route-card__metric">{stageSummaries[stage.key].value}</div>
            <div className="route-card__hint">{stageSummaries[stage.key].hint}</div>
            <div className="route-card__footer">
              <span>{characters.length} 个角色配置</span>
              <Link className="route-card__action" to={stage.path}>
                {selectedProject ? "进入阶段" : "预览空白页"}
              </Link>
            </div>
          </article>
        ))}
      </section>
    </div>
  );
}
