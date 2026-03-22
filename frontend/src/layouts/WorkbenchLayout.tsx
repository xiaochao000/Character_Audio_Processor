import { NavLink, Outlet, useLocation } from "react-router-dom";

import { getProjectStatusLabel, stageDefinitions } from "../app/catalog";
import { useWorkspace } from "../app/workspace";

export function WorkbenchLayout() {
  const location = useLocation();
  const { environment, projects, selectedProject, selectedProjectId, setSelectedProjectId, errorMessage } = useWorkspace();

  const currentStage = stageDefinitions.find((stage) => location.pathname === stage.path) ?? stageDefinitions[0];

  return (
    <div className="app-shell">
      <header className="app-shell__header">
        <div>
          <NavLink className="brand brand--link" to="/">
            CAP Studio
          </NavLink>
          <div className="app-shell__eyebrow">动画角色语音数据集自动化平台</div>
        </div>

        <div className="app-shell__controls">
          <select
            aria-label="选择项目"
            className="project-picker"
            value={selectedProjectId ?? ""}
            onChange={(event) => setSelectedProjectId(event.target.value ? Number(event.target.value) : null)}
          >
            <option value="">请选择项目</option>
            {projects.map((project) => (
              <option key={project.id} value={project.id}>
                {project.name}
              </option>
            ))}
          </select>
          <NavLink className="ghost-link" to="/">
            返回导航页
          </NavLink>
        </div>
      </header>

      <section className="app-shell__hero">
        <div className="app-shell__hero-copy">
          <span className="eyebrow">当前路由 {currentStage.routeSuffix}</span>
          <h1>{currentStage.headline}</h1>
          <p>{currentStage.description}</p>
        </div>

        <div className="app-shell__hero-meta">
          <div className="status-chip">
            <span>当前项目</span>
            <strong>{selectedProject?.name ?? "未选择"}</strong>
          </div>
          <div className="status-chip">
            <span>项目状态</span>
            <strong>{selectedProject ? getProjectStatusLabel(selectedProject.status) : "请先选择项目"}</strong>
          </div>
          <div className="status-chip">
            <span>环境状态</span>
            <strong>
              ffmpeg {environment?.ffmpeg_available ? "已就绪" : "缺失"} · yt-dlp {environment?.yt_dlp_available ? "已就绪" : "缺失"}
            </strong>
          </div>
        </div>
      </section>

      <nav className="stage-nav">
        {stageDefinitions.map((stage) => (
          <NavLink
            key={stage.key}
            className={({ isActive }) => (isActive ? "stage-nav__link stage-nav__link--active" : "stage-nav__link")}
            to={stage.path}
          >
            <span>{stage.label}</span>
            <small>{stage.routeSuffix}</small>
          </NavLink>
        ))}
      </nav>

      {errorMessage ? <div className="shell-error-strip">最近一次操作报错：{errorMessage}</div> : null}

      <main className="app-shell__body">
        <Outlet />
      </main>
    </div>
  );
}
