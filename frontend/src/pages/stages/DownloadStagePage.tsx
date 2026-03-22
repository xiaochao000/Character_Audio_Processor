import { ChangeEvent, useRef } from "react";
import { Link } from "react-router-dom";

import { Episode, mediaUrlFromPath } from "../../api/client";
import {
  getDownloadStatusLabel,
  getProcessStatusLabel,
  getProjectStatusLabel,
} from "../../app/catalog";
import { useWorkspace } from "../../app/workspace";
import { ActivityLog } from "../../components/ActivityLog";

export function DownloadStagePage() {
  const {
    environment,
    selectedProject,
    pendingEpisodes,
    completedEpisodes,
    currentEpisode,
    currentDownloadingEpisode,
    selectedEpisodeId,
    setSelectedEpisodeId,
    overviewCards,
    segmentSummary,
    logs,
    errorMessage,
    busy,
    queueDiscovery,
    startSequentialDownload,
    pauseDownloads,
    resumeDownloads,
    runPipeline,
    queueExport,
    prioritizeEpisodeDownload,
    uploadEpisodeAudio,
  } = useWorkspace();

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const manualUploadRef = useRef<HTMLInputElement | null>(null);

  async function handleEpisodeClick(episode: Episode) {
    setSelectedEpisodeId(episode.id);
    if (episode.download_status === "done") {
      return;
    }
    audioRef.current?.pause();
    await prioritizeEpisodeDownload(episode);
  }

  function selectPreviousEpisode() {
    if (!currentEpisode) return;
    const source = [...pendingEpisodes, ...completedEpisodes];
    const index = source.findIndex((episode) => episode.id === currentEpisode.id);
    if (index > 0) {
      setSelectedEpisodeId(source[index - 1].id);
    }
  }

  function selectNextEpisode() {
    if (!currentEpisode) return;
    const source = [...pendingEpisodes, ...completedEpisodes];
    const index = source.findIndex((episode) => episode.id === currentEpisode.id);
    if (index >= 0 && index < source.length - 1) {
      setSelectedEpisodeId(source[index + 1].id);
    }
  }

  async function handleManualUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    await uploadEpisodeAudio(file);
  }

  const playablePath = currentEpisode ? currentEpisode.raw_audio_path || currentEpisode.denoised_audio_path : null;

  return (
    <div className="download-stage">
      <aside className="episode-column">
        <div className="episode-column__title">未下载 / 正在下载</div>
        <div className="episode-list">
          {pendingEpisodes.map((episode) => (
            <button
              key={episode.id}
              className={
                episode.id === selectedEpisodeId
                  ? "episode-item episode-item--selected"
                  : episode.download_status === "downloading"
                    ? "episode-item episode-item--downloading"
                    : "episode-item"
              }
              type="button"
              onClick={() => void handleEpisodeClick(episode)}
            >
              <div className="episode-item__index">EP {episode.sort_index}</div>
              <div className="episode-item__title">{episode.title}</div>
              <div className="episode-item__status">{getDownloadStatusLabel(episode.download_status)}</div>
            </button>
          ))}
          {pendingEpisodes.length === 0 ? <div className="empty-note">没有待下载剧集。</div> : null}
        </div>
      </aside>

      <main className="download-main">
        <section className="center-panel center-panel--title">
          <div className="title-stack title-stack--wide">
            <div>
              <span className="eyebrow">Route /workspace/download</span>
              <h2>音频下载工作台</h2>
            </div>
            <div className="title-stack__meta">
              <span>Python {environment?.python_version ?? "-"}</span>
              <span>ffmpeg {environment?.ffmpeg_available ? "已就绪" : "缺失"}</span>
              <span>yt-dlp {environment?.yt_dlp_available ? "已就绪" : "缺失"}</span>
              <span>Demucs {environment?.demucs_available ? "已安装" : "未安装"}</span>
              <span>GPU {environment?.gpu_hint ? "已检测到" : "未检测到"}</span>
            </div>
          </div>
        </section>

        <section className="center-panel center-panel--form">
          <div className="route-console">
            <div>
              <div className="route-console__title">导航页负责切换阶段，下载页负责保留原来的三栏操作习惯。</div>
              <p>左栏快速插队，右栏回放已完成音频，中间查看当前剧集状态并触发后续流水线。</p>
            </div>
            <div className="route-console__actions">
              <Link className="ghost-link ghost-link--filled" to="/">
                返回导航页
              </Link>
              <Link className="ghost-link" to="/workspace/process">
                去处理阶段
              </Link>
            </div>
          </div>
        </section>

        <section className="center-panel center-panel--viewer">
          {selectedProject ? (
            <>
              <div className="viewer__project-bar">
                <div>
                  <h3>{selectedProject.name}</h3>
                  <p>
                    {pendingEpisodes.length + completedEpisodes.length} 集，状态：{getProjectStatusLabel(selectedProject.status)}
                  </p>
                  <p className="viewer__seed-url">{selectedProject.seed_url}</p>
                </div>
                <div className="viewer__actions">
                  <button disabled={busy} type="button" onClick={() => void queueDiscovery()}>
                    重新发现剧集
                  </button>
                  <button
                    disabled={busy || pendingEpisodes.length + completedEpisodes.length === 0}
                    type="button"
                    onClick={() => void startSequentialDownload()}
                  >
                    顺序下载
                  </button>
                  <button disabled={busy || selectedProject.status !== "downloading"} type="button" onClick={() => void pauseDownloads()}>
                    暂停下载
                  </button>
                  <button disabled={busy || selectedProject.status !== "paused"} type="button" onClick={() => void resumeDownloads()}>
                    继续下载
                  </button>
                  <button disabled={busy || completedEpisodes.length === 0} type="button" onClick={() => void runPipeline()}>
                    运行全流程
                  </button>
                  <button disabled={busy || segmentSummary.accepted === 0} type="button" onClick={() => void queueExport()}>
                    导出已采纳片段
                  </button>
                </div>
              </div>

              <div className="summary-grid">
                {overviewCards.map((card) => (
                  <div key={card.title} className="summary-card">
                    <div className="summary-card__title">{card.title}</div>
                    <div className="summary-card__value">{card.value}</div>
                    <div className="summary-card__hint">{card.hint}</div>
                  </div>
                ))}
              </div>

              {currentEpisode ? (
                <div className="workspace-section">
                  <div className="workspace-section__header">
                    <div>
                      <div className="viewer__episode-title">{currentEpisode.title}</div>
                      <div className="viewer__episode-meta">
                        <span>第 {currentEpisode.sort_index} 集</span>
                        <span>下载：{getDownloadStatusLabel(currentEpisode.download_status)}</span>
                        <span>处理：{getProcessStatusLabel(currentEpisode.process_status)}</span>
                      </div>
                    </div>
                    <div className="workspace-inline-actions">
                      <button type="button" onClick={selectPreviousEpisode}>
                        上一集
                      </button>
                      <button type="button" onClick={selectNextEpisode}>
                        下一集
                      </button>
                    </div>
                  </div>

                  <div className="viewer__player-bar">
                    <span>
                      {currentDownloadingEpisode
                        ? `当前下载：${currentDownloadingEpisode.title}`
                        : selectedProject.status === "paused"
                          ? "下载已暂停"
                          : "当前没有下载任务"}
                    </span>
                    <span>点击左侧待下载剧集可立即插队；完成后将从下一集继续。</span>
                  </div>

                  {playablePath ? (
                    <audio ref={audioRef} controls src={mediaUrlFromPath(playablePath)} />
                  ) : (
                    <div className="viewer__placeholder">该集尚未下载完成。点击左侧卡片即可开始或插队下载。</div>
                  )}

                  <div className="download-note-grid">
                    <div className="mini-card">
                      <div className="mini-card__title">顺序下载</div>
                      <div className="mini-card__body">默认按集数前进，手动插队后会从该集的下一集继续。</div>
                    </div>
                    <div className="mini-card">
                      <div className="mini-card__title">暂停 / 继续</div>
                      <div className="mini-card__body">暂停会中断当前下载并保留队列位置，继续后从上次位置恢复。</div>
                    </div>
                    <div className="mini-card">
                      <div className="mini-card__title">进入处理阶段</div>
                      <div className="mini-card__body">下载完成后切到 `/workspace/process`，在那里统一观察整批任务执行。</div>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="viewer__placeholder">先回导航页创建项目或等待剧集发现完成。</div>
              )}
            </>
          ) : (
            <div className="viewer__placeholder">
              还没有选中项目。请先从<Link className="text-link" to="/">导航页</Link>创建或切换项目，再回到下载阶段。
            </div>
          )}
        </section>

        <ActivityLog errorMessage={errorMessage} logs={logs} />
      </main>

      <aside className="episode-column">
        <div className="episode-column__title episode-column__title--split">
          <span>已下载完成</span>
          <button disabled={!selectedProject || busy} type="button" onClick={() => manualUploadRef.current?.click()}>
            导入 WAV
          </button>
        </div>
        <input
          ref={manualUploadRef}
          accept=".wav,audio/wav,audio/x-wav"
          className="hidden-file-input"
          type="file"
          onChange={(event) => void handleManualUpload(event)}
        />
        <div className="episode-list">
          {completedEpisodes.map((episode) => (
            <button
              key={episode.id}
              className={episode.id === selectedEpisodeId ? "episode-item episode-item--selected" : "episode-item"}
              type="button"
              onClick={() => setSelectedEpisodeId(episode.id)}
            >
              <div className="episode-item__index">EP {episode.sort_index}</div>
              <div className="episode-item__title">{episode.title}</div>
              <div className="episode-item__status">{episode.metadata_json.manual_upload ? "手动导入完成" : "已下载完成"}</div>
            </button>
          ))}
          {completedEpisodes.length === 0 ? <div className="empty-note">暂无已完成音频。</div> : null}
        </div>
      </aside>
    </div>
  );
}
