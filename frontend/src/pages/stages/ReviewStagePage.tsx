import { useEffect, useState } from "react";

import { mediaUrlFromPath } from "../../api/client";
import { getReviewStateLabel } from "../../app/catalog";
import { useWorkspace } from "../../app/workspace";
import { ActivityLog } from "../../components/ActivityLog";
import { SectionCard } from "../../components/SectionCard";
import { WaveEditor } from "../../components/WaveEditor";

export function ReviewStagePage() {
  const {
    characters,
    episodeTitleById,
    errorMessage,
    logs,
    segmentCharacterFilter,
    segmentReviewFilter,
    segmentSummary,
    segments,
    selectedSegment,
    selectedSegmentId,
    setSegmentCharacterFilter,
    setSegmentReviewFilter,
    setSelectedSegmentId,
    splitSegment,
    trimSegment,
    updateSegment,
  } = useWorkspace();

  const [draftNotes, setDraftNotes] = useState("");

  useEffect(() => {
    setDraftNotes(selectedSegment?.notes ?? "");
  }, [selectedSegment]);

  async function saveNotes() {
    if (!selectedSegment) return;
    await updateSegment(selectedSegment.id, { notes: draftNotes });
  }

  async function handleTrim(startOffset: number, endOffset: number) {
    if (!selectedSegment) return;
    await trimSegment(selectedSegment.id, startOffset, endOffset);
  }

  async function handleSplit(splitOffset: number) {
    if (!selectedSegment) return;
    await splitSegment(selectedSegment.id, splitOffset);
  }

  return (
    <div className="stage-page">
      <SectionCard title="复核队列" subtitle="把自动结果里的灰区片段集中到一个独立路由，避免和下载控制台互相抢空间。">
        <div className="stage-page__headline-grid">
          <div className="hero-stat-card">
            <span>已采纳</span>
            <strong>{segmentSummary.accepted}</strong>
            <p>高置信度片段会直接进入已采纳集合。</p>
          </div>
          <div className="hero-stat-card">
            <span>待复核</span>
            <strong>{segmentSummary.needsReview}</strong>
            <p>灰区片段不会阻塞整批输出，但会在这里集中处理。</p>
          </div>
          <div className="hero-stat-card">
            <span>已拒绝</span>
            <strong>{segmentSummary.rejected}</strong>
            <p>低置信度、多人重叠和严重噪声会直接落到已拒绝。</p>
          </div>
        </div>
      </SectionCard>

      <SectionCard title="筛选与编辑" subtitle="这一页对应 `/workspace/review`，专门承接角色片段复核。">
        <div className="segment-toolbar">
          <select value={segmentReviewFilter} onChange={(event) => setSegmentReviewFilter(event.target.value)}>
            <option value="">全部审核状态</option>
            <option value="accepted">已采纳</option>
            <option value="needs_review">待复核</option>
            <option value="rejected">已拒绝</option>
          </select>
          <select
            value={segmentCharacterFilter ?? ""}
            onChange={(event) => setSegmentCharacterFilter(event.target.value ? Number(event.target.value) : null)}
          >
            <option value="">全部角色</option>
            {characters.map((character) => (
              <option key={character.id} value={character.id}>
                {character.name}
              </option>
            ))}
          </select>
        </div>

        <div className="segment-layout">
          <div className="segment-list">
            {segments.map((segment) => (
              <button
                key={segment.id}
                className={segment.id === selectedSegmentId ? "segment-item segment-item--selected" : "segment-item"}
                type="button"
                onClick={() => setSelectedSegmentId(segment.id)}
              >
                <div className="segment-item__title">
                  片段 {segment.id} · {episodeTitleById.get(segment.episode_id) ?? `EP ${segment.episode_id}`}
                </div>
                <div className="segment-item__meta">
                  <span>{segment.duration_seconds.toFixed(2)}s</span>
                  <span>匹配 {segment.match_score.toFixed(2)}</span>
                  <span>质量 {segment.quality_grade}</span>
                  <span>{getReviewStateLabel(segment.review_state)}</span>
                </div>
              </button>
            ))}
            {segments.length === 0 ? <div className="empty-note">当前筛选条件下没有片段。</div> : null}
          </div>

          <div className="segment-detail">
            {selectedSegment ? (
              <>
                <div className="segment-detail__header">
                  <div>
                    <div className="viewer__episode-title">
                      片段 {selectedSegment.id} · {episodeTitleById.get(selectedSegment.episode_id) ?? "-"}
                    </div>
                    <div className="viewer__episode-meta">
                      <span>
                        {selectedSegment.start_seconds.toFixed(2)}s - {selectedSegment.end_seconds.toFixed(2)}s
                      </span>
                      <span>匹配分 {selectedSegment.match_score.toFixed(2)}</span>
                      <span>质量分 {selectedSegment.quality_score.toFixed(1)}</span>
                    </div>
                  </div>
                </div>

                <audio controls src={mediaUrlFromPath(selectedSegment.file_path)} />

                <div className="segment-form-grid">
                  <label>
                    角色归属
                    <select
                      value={selectedSegment.assigned_character_id ?? ""}
                      onChange={(event) =>
                        void updateSegment(selectedSegment.id, {
                          assigned_character_id: event.target.value ? Number(event.target.value) : null,
                        })
                      }
                    >
                      <option value="">未指定</option>
                      {characters.map((character) => (
                        <option key={character.id} value={character.id}>
                          {character.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    审核状态
                    <select
                      value={selectedSegment.review_state}
                      onChange={(event) => void updateSegment(selectedSegment.id, { review_state: event.target.value })}
                    >
                      <option value="accepted">已采纳</option>
                      <option value="needs_review">待复核</option>
                      <option value="rejected">已拒绝</option>
                    </select>
                  </label>
                  <label>
                    质量等级
                    <select
                      value={selectedSegment.quality_grade}
                      onChange={(event) => void updateSegment(selectedSegment.id, { quality_grade: event.target.value })}
                    >
                      <option value="A">A</option>
                      <option value="B">B</option>
                      <option value="C">C</option>
                      <option value="D">D</option>
                    </select>
                  </label>
                </div>

                <div className="notes-editor">
                  <label htmlFor="segment-notes">复核备注</label>
                  <textarea
                    id="segment-notes"
                    placeholder="记录误识别原因、推荐动作或人工修剪说明"
                    value={draftNotes}
                    onChange={(event) => setDraftNotes(event.target.value)}
                  />
                  <div className="notes-editor__actions">
                    <button type="button" onClick={() => void saveNotes()}>
                      保存备注
                    </button>
                  </div>
                </div>

                <WaveEditor
                  audioUrl={mediaUrlFromPath(selectedSegment.file_path)}
                  duration={selectedSegment.duration_seconds}
                  onSplit={handleSplit}
                  onTrim={handleTrim}
                />
              </>
            ) : (
              <div className="viewer__placeholder">处理完成后，这里会显示自动切分出的片段。</div>
            )}
          </div>
        </div>
      </SectionCard>

      <ActivityLog errorMessage={errorMessage} logs={logs} />
    </div>
  );
}
